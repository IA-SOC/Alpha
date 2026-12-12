"""#206 bounded Cosmic Ray campaign in disposable copies, plus before/after checks."""

import argparse
import ast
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
DEFAULT_PROFILE = "s6-206-stable-v1"
PROFILES = {
    DEFAULT_PROFILE: {"modules": MODULES, "tests": TESTS, "functions": {}},
    "s7-252-guard-hypotheses-v1": {
        "modules": ("core/llm_guard.py", "agent/investigation.py"),
        "tests": (
            "tests/security/test_llm_security.py",
            "tests/unit/test_hypothesis_criteria.py",
        ),
        "pytest_args": (
            "-k",
            "not test_unsupported_model_claim_cannot_rewrite_canonical_findings",
        ),
        "functions": {
            "core/llm_guard.py": ("check_model_output",),
            "agent/investigation.py": (
                "ordinal_confidence",
                "_same_host_and_window",
                "_hypothesis_order",
                "build_attack_analysis",
                "correlated_attack_analysis",
            ),
        },
    },
}
PROFILES["s7-252-guard-hypotheses-v2"] = {
    **PROFILES["s7-252-guard-hypotheses-v1"],
    "excluded_mutants": {
        "025c7de747424bb7d085ee62f29f9be1fc126412c5c0bef03a5477eec04b0a71": {
            "expected": "**",
            "replacement": ">>",
            "reason": "Cosmic Ray treats dict unpacking as binary exponentiation; "
            ">>confidence is invalid Python, not an equivalent mutant",
        },
    },
}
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


def function_ranges(profile, workspace):
    ranges = {}
    for module, names in profile["functions"].items():
        tree = ast.parse((workspace / module).read_text(encoding="utf-8"))
        found = {
            node.name: (node.lineno, node.end_lineno)
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        if set(names) - found.keys():
            raise ValueError(f"Missing profile functions in {module}")
        ranges[module] = [found[name] for name in names]
    return ranges


def eligible(record, ranges):
    return not ranges or any(
        start <= record["start"][0] <= record["end"][0] <= end
        for start, end in ranges[record["module"]]
    )


def validated_exclusions(profile, workspace, inventory):
    records = {}
    for item in inventory:
        record = mutation_record(item)
        records[record["id"]] = record
    excluded = []
    for identity, policy in profile.get("excluded_mutants", {}).items():
        if identity not in records:
            raise ValueError("Excluded mutant identity changed; review the profile")
        record = records[identity]
        source = (workspace / record["module"]).read_text(encoding="utf-8")
        ast.parse(source)
        lines = source.splitlines(keepends=True)
        start, end = record["start"], record["end"]
        if start[0] != end[0]:
            raise ValueError("Exclusion requires a verified single-line replacement")
        line = lines[start[0] - 1]
        if line[start[1] : end[1]] != policy["expected"]:
            raise ValueError("Excluded mutant source changed")
        lines[start[0] - 1] = line[: start[1]] + policy["replacement"] + line[end[1] :]
        try:
            ast.parse("".join(lines))
        except SyntaxError:
            excluded.append({**record, **policy, "status": "invalid_syntax"})
        else:
            raise ValueError("Cannot exclude a syntactically valid mutant")
    return excluded


def select(items, per_module, modules=MODULES, ranges=None, excluded=()):
    by_module = defaultdict(list)
    for item in items:
        record = mutation_record(item)
        if record["module"] not in modules:
            raise ValueError("Unexpected mutation module")
        if eligible(record, ranges) and record["id"] not in excluded:
            by_module[record["module"]].append((record, item))
    selected = []
    for module in modules:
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


def run(output, per_module, profile_name=DEFAULT_PROFILE):
    from cosmic_ray.work_db import WorkDB, use_db
    from cosmic_ray.work_item import WorkerOutcome, WorkResult

    if version("cosmic-ray") != TOOL_VERSION:
        raise ValueError(
            f"Install cosmic-ray=={TOOL_VERSION} from requirements-mutation.txt"
        )
    profile = PROFILES[profile_name]
    modules, tests = profile["modules"], profile["tests"]
    test_args = [*tests, *profile.get("pytest_args", ())]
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
    ranges = function_ranges(profile, workspace)
    sources = {path: digest(workspace / path) for path in modules}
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
        [Path(sys.executable).as_posix(), "scripts/mutation_pytest.py", *test_args]
    )
    config = output / "cosmic-ray.toml"
    config.write_text(
        "[cosmic-ray]\nmodule-path = "
        + json.dumps(list(modules))
        + f"\ntimeout = {TIMEOUT}\nexcluded-modules = []\ntest-command = "
        + json.dumps(test_command)
        + '\n[cosmic-ray.distributor]\nname = "local"\n',
        encoding="utf-8",
    )
    baseline = command(
        [sys.executable, "scripts/mutation_pytest.py", *test_args],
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
        exclusions = validated_exclusions(profile, workspace, inventory)
        if any(not eligible(record, ranges) for record in exclusions):
            raise ValueError("Excluded mutant is outside the profile functions")
        excluded = {record["id"] for record in exclusions}
        selected = select(inventory, per_module, modules, ranges, excluded)
        range_candidates = sum(
            eligible(mutation_record(item), ranges) for item in inventory
        )
        candidates = range_candidates - len(exclusions)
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
                "candidates": candidates,
                "invalid_excluded": len(exclusions),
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
    if sources != {path: digest(workspace / path) for path in modules}:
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
        "profile": profile_name,
        "selection": {
            "functions": profile["functions"],
            "ranges": ranges,
            "excluded_mutants": exclusions,
        },
        "test_args": test_args,
        "cosmic_ray": TOOL_VERSION,
        "runtime": runtime,
        "harness": harness,
        "environment": {"python": sys.version, "platform": sys.platform},
        "python": platform.python_version(),
        "platform": platform.platform(),
        "revision": revision,
        "sources": sources,
        "test_sources": {path: digest(workspace / path) for path in tests},
        "baseline": evidence,
        "inventory": len(inventory),
        "candidates": candidates,
        "range_candidates": range_candidates,
        "excluded_mutants": exclusions,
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
    for key in ("selection", "test_args"):
        if before.get(key) != after.get(key):
            raise ValueError(f"Incomparable campaign {key}")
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
    campaign.add_argument("--profile", choices=PROFILES, default=DEFAULT_PROFILE)
    campaign.add_argument("--per-module", type=int)
    comparison = actions.add_parser("compare")
    comparison.add_argument("before", type=Path)
    comparison.add_argument("after", type=Path)
    args = parser.parse_args()
    if args.action == "run":
        limit = 200 if args.profile == DEFAULT_PROFILE else 20
        count = args.per_module
        if count is None:
            count = 40 if args.profile == DEFAULT_PROFILE else 10
        if not 1 <= count <= limit:
            parser.error(f"per-module must be between 1 and {limit}")
        run(args.output, count, args.profile)
    else:
        result = compare(
            json.loads(args.before.read_text()), json.loads(args.after.read_text())
        )
        print(json.dumps(result, indent=2))
        return 0 if result["preserved"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
