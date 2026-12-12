"""#206 bounded Cosmic Ray campaign in disposable copies, plus before/after checks."""

import argparse
import hashlib
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COPY_DIRECTORIES = (
    "app",
    "agent",
    "core",
    "orchestrator",
    "servers",
    "skills",
    "tests",
)
MODULES = ("app/services/export_redaction.py", "app/services/correlation.py")
TESTS = (
    "tests/security/test_export_redaction.py",
    "tests/unit/test_correlation_engine.py",
)
MARKER = "SOC_MUTATION_RESULT "
TOOL_VERSION = "8.9.0"
TIMEOUT = 20.0


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def output_path(path):
    resolved = path.resolve()
    if any(
        resolved.is_relative_to((ROOT / name).resolve()) for name in COPY_DIRECTORIES
    ):
        raise ValueError("Output must be outside the source trees being copied")
    return resolved


def test_evidence(output):
    lines = [
        line[len(MARKER) :]
        for line in (output or "").splitlines()
        if line.startswith(MARKER)
    ]
    if len(lines) != 1:
        return None
    try:
        result = json.loads(lines[0])
        if not isinstance(result, dict) or not all(
            type(result.get(key)) is int and result[key] >= 0
            for key in ("exit_code", "collected", "failures", "errors", "subtests")
        ):
            return None
    except (ValueError, TypeError):
        return None
    return result


def verdict(worker, test_outcome, output):
    if worker != "normal":
        return "worker_error"
    if output == "timeout":
        return "timeout"
    evidence = test_evidence(output)
    if evidence is None or evidence["collected"] <= 0:
        return "runner_error"
    if evidence["errors"] or evidence["exit_code"] not in (0, 1):
        return "test_error"
    if test_outcome == "killed" and evidence["exit_code"] == 1 and evidence["failures"]:
        return "killed"
    if (
        test_outcome == "survived"
        and evidence["exit_code"] == 0
        and not evidence["failures"]
    ):
        return "survived"
    return "runner_error"


def mutation_record(item):
    [spec] = item.mutations
    record = {
        "module": spec.module_path.as_posix(),
        "operator": spec.operator_name,
        "occurrence": spec.occurrence,
        "start": list(spec.start_pos),
        "end": list(spec.end_pos),
        "operator_args": spec.operator_args,
    }
    identity = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
    return {"id": identity, **record}


def select(items, per_module):
    by_module = defaultdict(list)
    for item in items:
        record = mutation_record(item)
        if record["module"] not in MODULES:
            raise ValueError("Unexpected mutation module")
        by_module[record["module"]].append((record, item))
    selected = []
    for module in MODULES:
        if not by_module[module]:
            raise ValueError(f"No generated mutations for {module}")
        selected.extend(
            sorted(by_module[module], key=lambda pair: pair[0]["id"])[:per_module]
        )
    return selected


def command(args, workspace, env, log):
    result = subprocess.run(
        args, cwd=workspace, env=env, capture_output=True, text=True, encoding="utf-8"
    )
    log.write_text(result.stdout + result.stderr, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}); inspect {log}")
    return result.stdout


def run(output, per_module):
    from cosmic_ray.work_db import WorkDB, use_db
    from cosmic_ray.work_item import WorkerOutcome, WorkResult

    if version("cosmic-ray") != TOOL_VERSION:
        raise ValueError(
            f"Install cosmic-ray=={TOOL_VERSION} from requirements-mutation.txt"
        )
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    output = output_path(output)
    output.mkdir(parents=True, exist_ok=False)
    workspace = output / "workspace"
    workspace.mkdir()
    for name in COPY_DIRECTORIES:
        shutil.copytree(
            ROOT / name,
            workspace / name,
            ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc", ".venv", ".git", ".env", ".env.*"
            ),
        )
    (workspace / "scripts").mkdir()
    shutil.copy2(
        ROOT / "scripts/mutation_pytest.py", workspace / "scripts/mutation_pytest.py"
    )
    shutil.copy2(ROOT / "pyproject.toml", workspace / "pyproject.toml")
    sources = {path: digest(workspace / path) for path in MODULES}
    runtime = {
        path.relative_to(workspace).as_posix(): digest(path)
        for name in ("app", "agent", "core", "orchestrator", "servers", "skills")
        for path in sorted((workspace / name).rglob("*"))
        if path.is_file()
    }
    harness = {
        path: digest(ROOT / path)
        for path in (
            "scripts/mutation_check.py",
            "scripts/mutation_pytest.py",
            "pyproject.toml",
            "tests/conftest.py",
            "requirements-dev.txt",
            "requirements.txt",
        )
    }
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "LLM_PROVIDER": "none",
        "SOC_AUTO_INVESTIGATE": "false",
    }
    env.pop("GEMINI_API_KEY", None)
    env.pop("PYTHONPATH", None)
    (output / "temp").mkdir()
    env["TEMP"] = env["TMP"] = str(output / "temp")
    test_command = shlex.join(
        [Path(sys.executable).as_posix(), "scripts/mutation_pytest.py"]
    )
    config = output / "cosmic-ray.toml"
    config.write_text(
        "[cosmic-ray]\nmodule-path = "
        + json.dumps(list(MODULES))
        + f"\ntimeout = {TIMEOUT}\nexcluded-modules = []\ntest-command = "
        + json.dumps(test_command)
        + '\n[cosmic-ray.distributor]\nname = "local"\n',
        encoding="utf-8",
    )
    baseline = command(
        [sys.executable, "scripts/mutation_pytest.py"],
        workspace,
        env,
        output / "baseline.log",
    )
    evidence = test_evidence(baseline)
    if verdict("normal", "survived", baseline) != "survived":
        raise RuntimeError("Unmutated tests did not pass with verifiable collection")
    print(json.dumps({"event": "baseline", **evidence}), flush=True)
    cosmic = [sys.executable, "-c", "from cosmic_ray.cli import main; main()"]
    database = output / "session.sqlite"
    command(
        [*cosmic, "init", str(config), str(database)],
        workspace,
        env,
        output / "init.log",
    )
    with use_db(database, mode=WorkDB.Mode.open) as db:
        inventory = db.work_items
        selected = select(inventory, per_module)
        selected_ids = {item.job_id for _, item in selected}
        db.set_multiple_results(
            [item.job_id for item in inventory if item.job_id not in selected_ids],
            WorkResult(worker_outcome=WorkerOutcome.SKIPPED),
        )
    print(
        json.dumps(
            {
                "event": "mutations",
                "inventory": len(inventory),
                "selected": len(selected),
            }
        ),
        flush=True,
    )
    command(
        [*cosmic, "exec", str(config), str(database)],
        workspace,
        env,
        output / "exec.log",
    )
    if sources != {path: digest(workspace / path) for path in MODULES}:
        raise RuntimeError("Cosmic Ray did not restore the disposable source files")
    with use_db(database, mode=WorkDB.Mode.open) as db:
        results = dict(db.results)
    records = []
    for record, item in selected:
        result = results.get(item.job_id)
        status = (
            "pending"
            if result is None
            else verdict(
                result.worker_outcome.value,
                result.test_outcome.value if result.test_outcome else None,
                result.output,
            )
        )
        records.append(
            {**record, "status": status, "diff": result.diff if result else None}
        )
    counts = dict(Counter(record["status"] for record in records))
    report = {
        "profile": "s6-206-stable-v1",
        "cosmic_ray": TOOL_VERSION,
        "runtime": runtime,
        "harness": harness,
        "environment": {"python": sys.version, "platform": sys.platform},
        "python": platform.python_version(),
        "platform": platform.platform(),
        "revision": revision,
        "sources": sources,
        "test_sources": {path: digest(workspace / path) for path in TESTS},
        "baseline": evidence,
        "inventory": len(inventory),
        "per_module": per_module,
        "timeout_seconds": TIMEOUT,
        "selected": len(records),
        "counts": counts,
        "mutants": records,
    }
    (output / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "event": "complete",
                "counts": counts,
                "output": str(output / "summary.json"),
            }
        ),
        flush=True,
    )
    if any(status not in ("killed", "survived") for status in counts):
        raise RuntimeError(
            "Campaign has non-verdict outcomes; "
            "do not count errors/timeouts as detected mutants"
        )
    return report


def compare(before, after):
    for key in (
        "profile",
        "cosmic_ray",
        "sources",
        "runtime",
        "harness",
        "environment",
        "per_module",
        "timeout_seconds",
    ):
        if before[key] != after[key]:
            raise ValueError(f"Incomparable campaign {key}")
    first = {item["id"]: item["status"] for item in before["mutants"]}
    second = {item["id"]: item["status"] for item in after["mutants"]}
    if (
        not first
        or len(first) != len(before["mutants"])
        or len(second) != len(after["mutants"])
        or first.keys() != second.keys()
    ):
        raise ValueError("Mutant identities differ or are duplicated")
    for report in (before, after):
        baseline = report["baseline"]
        if (
            baseline["exit_code"]
            or baseline["failures"]
            or baseline["errors"]
            or baseline["collected"] <= 0
        ):
            raise ValueError("Unmutated test baseline did not pass")
        if report["counts"] != dict(
            Counter(item["status"] for item in report["mutants"])
        ):
            raise ValueError("Outcome totals do not match mutant records")
    if any(
        status not in ("killed", "survived")
        for status in [*first.values(), *second.values()]
    ):
        raise ValueError("Unresolved timeouts, errors or pending mutants")
    lost = [key for key in first if first[key] == "killed" and second[key] != "killed"]
    return {
        "same_mutants": len(first),
        "lost_detection": lost,
        "preserved": not lost,
        "before": before["counts"],
        "after": after["counts"],
        "before_tests": before["baseline"],
        "after_tests": after["baseline"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    campaign = actions.add_parser("run")
    campaign.add_argument("--output", type=Path, required=True)
    campaign.add_argument("--per-module", type=int, default=40)
    comparison = actions.add_parser("compare")
    comparison.add_argument("before", type=Path)
    comparison.add_argument("after", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        if not 1 <= args.per_module <= 200:
            parser.error("per-module must be between 1 and 200")
        run(args.output, args.per_module)
    else:
        result = compare(
            json.loads(args.before.read_text()), json.loads(args.after.read_text())
        )
        print(json.dumps(result, indent=2))
        return 0 if result["preserved"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
