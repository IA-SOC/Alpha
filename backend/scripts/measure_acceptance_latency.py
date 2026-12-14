"""Measure acceptance-to-report latency (#215) against a real local server.

    python scripts/measure_acceptance_latency.py --alerts 50 --runs 5
    # real Gemini, spends tokens:
    python scripts/measure_acceptance_latency.py --alerts 50 --live

Starts one backend process (uvicorn, one worker) with an isolated SQLite database,
submits a deterministic synthetic case with up to 50 alerts, and times POST /cases
until the report can be read. Offline runs have no Gemini key, so the model review is
reported as unavailable and only the deterministic engine is timed. A live run needs
GEMINI_API_KEY in the environment and makes one review per run (up to
1 + GEMINI_RETRY_ATTEMPTS calls per configured model; no client data is sent).
Offline and live numbers must never be mixed: the output says which one it is. The
target from the original requirements is 5 minutes for up to 50 alerts.
"""

import argparse
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
MAX_ALERTS = 50
TARGET_SECONDS = 300
TECHNIQUES = [
    ("T1110.001", "Password Guessing", "Credential Access", "Repeated failed logons"),
    ("T1078", "Valid Accounts", "Defense Evasion", "Successful logon after failures"),
    (
        "T1021.002",
        "SMB/Windows Admin Shares",
        "Lateral Movement",
        "Admin share accessed",
    ),
    ("T1059.001", "PowerShell", "Execution", "Encoded PowerShell command"),
]
NOISE = [
    ("5501", 3, "PAM: Login session opened."),
    ("5502", 3, "PAM: Login session closed."),
    ("2902", 7, "New package installed."),
    ("5715", 3, "sshd: authentication success."),
    ("60602", 9, "Application error event."),
]


def build_case(alert_count, name="LATENCY"):
    """A deterministic Wazuh case.

    About a quarter of the alerts carry native MITRE data.
    """
    if not 1 <= alert_count <= MAX_ALERTS:
        raise ValueError(f"alert_count must be between 1 and {MAX_ALERTS}")
    start = datetime(2026, 11, 29, 9, 0, 0, tzinfo=timezone.utc)
    alerts = []
    for index in range(alert_count):
        alert_id = f"{name}-{index + 1:03d}"
        when = (start + timedelta(seconds=index * 14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rule = {"level": 5}
        if index % 4 == 0:
            tid, technique, tactic, description = TECHNIQUES[
                (index // 4) % len(TECHNIQUES)
            ]
            rule.update(
                {
                    "id": f"1001{(index // 4) % len(TECHNIQUES)}",
                    "level": 10,
                    "description": description,
                    "groups": ["windows"],
                    "mitre": {
                        "id": [tid],
                        "technique": [technique],
                        "tactic": [tactic],
                    },
                }
            )
        else:
            rule_id, level, description = NOISE[index % len(NOISE)]
            rule.update(
                {
                    "id": rule_id,
                    "level": level,
                    "description": description,
                    "groups": ["syslog"],
                }
            )
        alerts.append(
            {
                "alert_id": alert_id,
                "source_system": "wazuh",
                "raw_alert": {
                    "id": alert_id,
                    "timestamp": when,
                    "rule": rule,
                    "agent": {"id": "001", "name": "syn-lat-01", "ip": "192.0.2.10"},
                    "data": {
                        "srcip": f"198.51.100.{index % 20 + 1}",
                        "dstuser": f"user{index % 5}",
                    },
                },
            }
        )
    return {
        "schema_version": "1.0",
        "case_id": name,
        "submitted_at": "2026-11-29T10:00:00Z",
        "alerts": alerts,
        "enrichments": [],
    }


def call(method, url, body=None, timeout=60, headers=None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read() or b"null")
    except HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")[:300]


def summarise(values):
    return {"min": min(values), "median": statistics.median(values), "max": max(values)}


def report_is_valid(result):
    """The run only counts when the saved investigation really carries a report."""
    report = result.get("report") if isinstance(result, dict) else None
    return isinstance(report, dict) and bool(report.get("executive_summary"))


def live_models(env):
    models = [
        env.get("GEMINI_MODEL", "gemini-3.6-flash"),
        *(
            m.strip()
            for m in env.get("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash").split(",")
            if m.strip()
        ),
    ]
    return list(dict.fromkeys(models))


def max_live_calls(env, runs):
    """Upper bound of Gemini requests.

    Every model may be tried 1 + GEMINI_RETRY_ATTEMPTS times.
    """
    retries = int(env.get("GEMINI_RETRY_ATTEMPTS", "2"))
    return runs * len(live_models(env)) * (retries + 1)


def measure_once(base, alert_count, run_index, limit_seconds):
    case = build_case(
        alert_count, name=f"LATENCY-{alert_count}-{run_index}-{int(time.time())}"
    )
    started = time.perf_counter()
    status, accepted = call("POST", f"{base}/api/v1/cases", case)
    if status != 201:
        raise RuntimeError(f"Case was not accepted: {status} {accepted}")
    admitted = time.perf_counter()
    case_id = accepted["case_id"]
    job = {}
    while time.perf_counter() - started < limit_seconds:
        _, job = call("GET", f"{base}/api/v1/cases/{case_id}/analysis-status")
        if job.get("status") in {"completed", "error"}:
            break
        time.sleep(0.1)
    status, result = call("GET", f"{base}/api/v1/cases/{case_id}/investigation")
    finished = time.perf_counter()
    ok = job.get("status") == "completed" and status == 200 and report_is_valid(result)
    review = ((result or {}).get("report", {}).get("model_review") or {}) if ok else {}
    phases = (
        {
            entry["node"]: entry["duration_ms"]
            for entry in (result or {}).get("audit_log", [])
        }
        if ok
        else {}
    )
    return {
        "run": run_index,
        "analysis_status": job.get("status"),
        "report_retrieved": ok,
        "admission_ms": round((admitted - started) * 1000),
        "acceptance_to_report_ms": round((finished - started) * 1000),
        "model_review": review.get("status", "not present"),
        "model": review.get("model"),
        "attempts": [
            f"{a['model']}:{a['outcome']}" for a in review.get("attempts", [])
        ],
        "phases_ms": phases,
    }


def git(*args):
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--alerts", type=int, default=MAX_ALERTS)
    parser.add_argument(
        "--runs", type=int, default=None, help="default: 5 offline, 1 live"
    )
    parser.add_argument(
        "--live", action="store_true", help="include real Gemini (needs GEMINI_API_KEY)"
    )
    parser.add_argument(
        "--limit", type=int, default=600, help="seconds to wait for each run"
    )
    parser.add_argument("--output", type=Path, help="write the JSON result here")
    args = parser.parse_args()
    runs = args.runs or (1 if args.live else 5)
    env = {**os.environ, "SOC_AUTO_INVESTIGATE": "true", "PYTHONIOENCODING": "utf-8"}
    if args.live:
        if not os.environ.get("GEMINI_API_KEY"):
            sys.exit("--live needs GEMINI_API_KEY in the environment")
        env["LLM_PROVIDER"] = "gemini"
        models = live_models(env)
        print(
            f"Live budget: {runs} run(s), at most {max_live_calls(env, runs)} Gemini "
            f"request(s) "
            f"({len(models)} model(s) x "
            f"{int(env.get('GEMINI_RETRY_ATTEMPTS', '2')) + 1} attempts each "
            f"if every attempt fails fast); about 11k-14.5k tokens per answered call: "
            f"{models}",
            file=sys.stderr,
        )
    else:
        env.pop("GEMINI_API_KEY", None)
        env["LLM_PROVIDER"] = "none"
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        base = f"http://127.0.0.1:{port}"
        env["CASE_DATABASE_PATH"] = str(Path(tmp) / "cases.sqlite3")
        server = subprocess.Popen(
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
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(200):
                try:
                    with urlopen(base + "/openapi.json", timeout=1):
                        break
                except (URLError, TimeoutError, ConnectionError):
                    time.sleep(0.1)
            else:
                sys.exit("The server did not become ready")
            results = [
                measure_once(base, args.alerts, index + 1, args.limit)
                for index in range(runs)
            ]
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
    good = [r for r in results if r["report_retrieved"]]
    seconds = [r["acceptance_to_report_ms"] / 1000 for r in good]
    report = {
        "mode": "live (Gemini included)" if args.live else "offline (Gemini excluded)",
        "revision": git("rev-parse", "--short", "HEAD"),
        "uncommitted_changes": bool(git("status", "--porcelain")),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpus": os.cpu_count(),
        },
        "configuration": {
            "alerts": args.alerts,
            "runs": runs,
            "workers": 1,
            "auto_investigate": True,
            "models": (env.get("GEMINI_MODEL"), env.get("GEMINI_FALLBACK_MODELS"))
            if args.live
            else None,
            "llm_timeout_seconds": env.get("LLM_TIMEOUT_SECONDS")
            if args.live
            else None,
        },
        "runs": results,
        "completed_runs": len(good),
        "acceptance_to_report_seconds": summarise(seconds) if seconds else None,
        "target_seconds": TARGET_SECONDS,
        "within_target": bool(seconds)
        and max(seconds) <= TARGET_SECONDS
        and len(good) == runs,
        "note": (
            "Admission alone, a timeout setting or a single fast run do not establish "
            "end-to-end performance; only the completed runs above were measured."
        ),
    }
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
