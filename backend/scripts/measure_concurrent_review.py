"""Check concurrent review of several open cases (#266) against a real local server.

    python scripts/measure_concurrent_review.py --cases 5 10

Starts one backend (uvicorn, one worker, isolated SQLite, no Gemini) and, for each
burst size N, runs N synthetic cases at the same time. Every case goes through
submit, automatic investigation, reading the report, a per-finding review and close,
handled by one of three simulated analysts. Each case also checks that a wrong
X-Analyst-Id gets 403, a stale revision gets 409, and that two analysts reviewing the
same case at once end with one 200 and one 409. Before the bursts one case per size
runs alone, so the concurrent results can be compared with it. Offline only: no
Gemini key is passed, so nothing is spent.
"""

import argparse
import json
import os
import platform
import re
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure_acceptance_latency import (  # noqa: E402
    ROOT,
    TARGET_SECONDS,
    build_case,
    call,
    git,
    summarise,
)

sys.path.insert(0, str(ROOT))
from app.services.finding_review import finding_keys  # noqa: E402

ANALYSTS = ["analyst-a", "analyst-b", "analyst-c"]
SIZES = [10, 25, 50]  # alerts per case, cycled so a burst mixes small and full cases


def fingerprint(report, name):
    """What must not depend on concurrency: findings and timeline, ids masked."""
    text = json.dumps(
        {
            "hypotheses": [h["statement"] for h in report["hypotheses"]],
            "techniques": sorted(t["technique_id"] for t in report["attack_mapping"]),
            "timeline": len(report.get("timeline", [])),
        },
        sort_keys=True,
    )
    return text.replace(name, "<case>")


def wait_for_report(base, case_id, limit):
    started = time.perf_counter()
    while time.perf_counter() - started < limit:
        _, job = call("GET", f"{base}/api/v1/cases/{case_id}/analysis-status")
        if isinstance(job, dict) and job.get("status") in {"completed", "error"}:
            break
        time.sleep(0.2)
    return call("GET", f"{base}/api/v1/cases/{case_id}/investigation")


def run_case(base, name, alerts, analyst, limit, others):
    """One analyst's full pass over one case; returns what was observed."""
    problems = []
    statuses = []
    started = time.perf_counter()
    status, accepted = call("POST", f"{base}/api/v1/cases", build_case(alerts, name))
    statuses.append(status)
    if status != 201:
        return {"name": name, "problems": [f"submit {status}"], "statuses": statuses}
    case_id = accepted["case_id"]
    status, result = wait_for_report(base, case_id, limit)
    statuses.append(status)
    report_seconds = time.perf_counter() - started
    if status != 200 or not isinstance(result, dict):
        return {"name": name, "problems": [f"report {status}"], "statuses": statuses}
    if result.get("submitted_case_id") not in (None, name):
        problems.append("report belongs to another submitted case")
    body = json.dumps(result)
    mixed = [other for other in others if other != name and other in body]
    if mixed:
        problems.append(f"report mentions other cases: {mixed[:3]}")
    revision = int(result.get("revision", 1))

    # A wrong analyst header and a stale revision must be refused without a run.
    instruction = {
        "analyst_id": analyst,
        "instruction": "Check the first alert again.",
        "revision": revision,
    }
    url = f"{base}/api/v1/cases/{case_id}/instructions"
    forbidden, _ = call("POST", url, instruction, headers={"X-Analyst-Id": "intruder"})
    stale, _ = call(
        "POST",
        url,
        {**instruction, "revision": revision + 1},
        headers={"X-Analyst-Id": analyst},
    )
    statuses += [forbidden, stale]
    if forbidden != 403:
        problems.append(f"wrong analyst got {forbidden}, expected 403")
    if stale != 409:
        problems.append(f"stale revision got {stale}, expected 409")

    # Two analysts review the same case at once: exactly one may win.
    decision = {
        "status": "validated",
        "notes": "Concurrent review check.",
        "run_id": result["run_id"],
        "findings": [
            {"finding_key": key, "status": "validated", "notes": "Checked."}
            for key in finding_keys(result["report"])
        ],
    }
    second = ANALYSTS[(ANALYSTS.index(analyst) + 1) % len(ANALYSTS)]
    with ThreadPoolExecutor(2) as pool:
        reviews = list(
            pool.map(
                lambda who: call(
                    "POST",
                    f"{base}/api/v1/cases/{case_id}/review",
                    {**decision, "analyst": who},
                )[0],
                [analyst, second],
            )
        )
    statuses += reviews
    if sorted(reviews) != [200, 409]:
        problems.append(f"double review got {reviews}, expected one 200 and one 409")

    status, closed = call(
        "PATCH", f"{base}/api/v1/cases/{case_id}", {"status": "closed"}
    )
    statuses.append(status)
    if status != 200 or not isinstance(closed, dict) or closed["status"] != "closed":
        problems.append(f"close got {status}")
    return {
        "name": name,
        "alerts": alerts,
        "analyst": analyst,
        "case_id": case_id,
        "report_seconds": round(report_seconds, 2),
        "fingerprint": fingerprint(result["report"], name),
        "statuses": statuses,
        "problems": problems,
    }


def burst(base, size, stamp, limit):
    names = [f"CONC-{size}-{index + 1}-{stamp}" for index in range(size)]
    jobs = [
        (name, SIZES[index % len(SIZES)], ANALYSTS[index % len(ANALYSTS)])
        for index, name in enumerate(names)
    ]
    started = time.perf_counter()
    with ThreadPoolExecutor(size) as pool:
        results = list(pool.map(lambda job: run_case(base, *job, limit, names), jobs))
    return results, round(time.perf_counter() - started, 2)


def start_server(port, env, log):
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--workers",
            "1",
        ],
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", type=int, nargs="+", default=[5, 10])
    parser.add_argument("--limit", type=int, default=600, help="seconds per report")
    parser.add_argument("--output", type=Path, help="write the JSON result here")
    args = parser.parse_args()
    env = {**os.environ, "SOC_AUTO_INVESTIGATE": "true", "PYTHONIOENCODING": "utf-8"}
    env.pop("GEMINI_API_KEY", None)
    env["LLM_PROVIDER"] = "none"
    stamp = int(time.time())
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        base = f"http://127.0.0.1:{port}"
        env["CASE_DATABASE_PATH"] = str(Path(tmp) / "cases.sqlite3")
        log_path = Path(tmp) / "server.log"
        with log_path.open("w", encoding="utf-8") as log:
            server = start_server(port, env, log)
            try:
                for _ in range(200):
                    try:
                        with urlopen(base + "/openapi.json", timeout=1):
                            break
                    except (URLError, TimeoutError, ConnectionError):
                        time.sleep(0.1)
                else:
                    sys.exit("The server did not become ready")
                alone = {
                    alerts: run_case(
                        base,
                        f"SOLO-{alerts}-{stamp}",
                        alerts,
                        ANALYSTS[0],
                        args.limit,
                        [],
                    )
                    for alerts in SIZES
                }
                bursts = {
                    size: burst(base, size, stamp, args.limit) for size in args.cases
                }
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
        server_log = log_path.read_text(encoding="utf-8", errors="replace")
    locked = len(re.findall(r"database is locked", server_log, re.IGNORECASE))
    errors_5xx = len(re.findall(r'" 5\d\d ', server_log))
    summary = []
    for size, (results, seconds) in bursts.items():
        for item in results:
            reference = alone.get(item.get("alerts"))
            if reference and item.get("fingerprint") != reference.get("fingerprint"):
                item["problems"].append("result differs from the same case run alone")
        times = [r["report_seconds"] for r in results if "report_seconds" in r]
        summary.append(
            {
                "concurrent_cases": size,
                "burst_seconds": seconds,
                "report_seconds": summarise(times) if times else None,
                "cases_with_problems": sum(1 for r in results if r["problems"]),
                "cases": results,
            }
        )
    solo_problems = [p for r in alone.values() for p in r["problems"]]
    passed = (
        not locked
        and not errors_5xx
        and not solo_problems
        and all(b["cases_with_problems"] == 0 for b in summary)
    )
    report = {
        "mode": "offline (Gemini excluded)",
        "revision": git("rev-parse", "--short", "HEAD"),
        "uncommitted_changes": bool(git("status", "--porcelain")),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpus": os.cpu_count(),
        },
        "configuration": {"workers": 1, "alerts_per_case": SIZES, "analysts": 3},
        "alone": {
            alerts: {k: r.get(k) for k in ("report_seconds", "problems")}
            for alerts, r in alone.items()
        },
        "bursts": summary,
        "server_log": {"database_locked": locked, "http_5xx": errors_5xx},
        "target_seconds": TARGET_SECONDS,
        "passed": passed,
    }
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
