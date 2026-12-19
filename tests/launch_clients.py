"""Launch real main_client.py processes for server2.py integration testing.

This is a process launcher, not a protocol simulator or a pass/fail oracle.
Only Python's standard library is required.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def nonnegative_int(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clients", type=positive_int, default=50)
    parser.add_argument("--duration", type=positive_int, default=120,
                        help="observation seconds after the last client starts")
    parser.add_argument("--stagger-ms", type=nonnegative_int, default=0,
                        help="delay between process starts; default starts in a burst")
    parser.add_argument("--output-dir", type=Path,
                        help="new directory for logs and summary.json")
    args = parser.parse_args()
    script = ROOT / "main_client.py"
    if not script.is_file():
        parser.error(f"client entry point is missing: {script}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    output = args.output_dir or ROOT / "tests" / "results" / stamp
    # Refuse to reuse a directory so earlier test evidence is preserved.
    output.mkdir(parents=True, exist_ok=False)
    records = []
    processes = []
    started = time.monotonic()
    interrupted = False
    launch_error = None
    print(f"Launching {args.clients} real clients from {script.name}.", flush=True)
    print(f"Logs: {output.resolve()}", flush=True)
    print("Start server2.py separately. Verify registration and actions there.", flush=True)
    try:
        for client_id in range(1, args.clients + 1):
            label = f"C{client_id:02d}"
            log_path = output / f"{label}.log"
            env = os.environ.copy()
            # Metadata for future application instrumentation; no app support assumed.
            env["CDDAP_TEST_CLIENT_ID"] = label
            with log_path.open("wb") as log:
                process = subprocess.Popen(
                    [sys.executable, "-u", str(script)], cwd=ROOT, env=env,
                    stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                )
            processes.append(process)
            records.append({"client": label, "pid": process.pid,
                            "log": log_path.name})
            if args.stagger_ms and client_id < args.clients:
                time.sleep(args.stagger_ms / 1000)
        deadline = time.monotonic() + args.duration
        next_status = 0
        while time.monotonic() < deadline:
            alive = sum(process.poll() is None for process in processes)
            if time.monotonic() >= next_status:
                print(f"Processes alive: {alive}/{args.clients}. "
                      "Protocol results require the test checklist.", flush=True)
                next_status = time.monotonic() + 10
            if not alive:
                break
            time.sleep(min(0.2, max(0, deadline - time.monotonic())))
    except KeyboardInterrupt:
        interrupted = True
        print("Stopping this launcher's client processes.", flush=True)
    except OSError as exc:
        launch_error = str(exc)
        print(f"Launch failed: {exc}", file=sys.stderr)
    finally:
        # Record unexpected exits before terminating our own remaining clients.
        for record, process in zip(records, processes):
            exit_code = process.poll()
            record["exit_before_cleanup"] = exit_code
            record["alive_before_cleanup"] = exit_code is None
        for process in processes:
            if process.poll() is None:
                process.terminate()
        cleanup_deadline = time.monotonic() + 5
        for process in processes:
            try:
                process.wait(timeout=max(0.01, cleanup_deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        for record in records:
            with (output / record["log"]).open(encoding="utf-8", errors="replace") as log:
                record["traceback_detected"] = any(
                    "Traceback (most recent call last):" in line for line in log
                )
        summary = {
            "entry_point": "main_client.py", "server_under_test": "server2.py",
            "requested_clients": args.clients, "started_clients": len(processes),
            "duration_seconds": round(time.monotonic() - started, 3),
            "interrupted": interrupted, "launch_error": launch_error,
            "clients_with_tracebacks": sum(r["traceback_detected"] for r in records),
            "protocol_verdict": "NOT_EVALUATED",
            "note": "A live process does not prove its worker threads, sync, or actions work.",
            "clients": records,
        }
        (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                             encoding="utf-8")
    print(f"Evidence saved to {output.resolve() / 'summary.json'}", flush=True)
    if launch_error or any(not r["alive_before_cleanup"] or r["traceback_detected"]
                           for r in records):
        return 1
    return 130 if interrupted else 0


if __name__ == "__main__":
    sys.exit(main())
