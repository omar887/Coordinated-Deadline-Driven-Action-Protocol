"""Run the four Project 3 network scenarios against the real server2.py / main_client.py.

Scenarios (netem is applied to the loopback interface, so it affects every
packet in both directions: client->server and server->client):

  baseline   no netem             all clients execute within +-5 ms of each other
  symmetric  delay 50ms           execution within +-15 ms of the target
  jitter     delay 40ms 20ms      execution within +-25 ms of the target
  loss       loss random 5% 10%   late commands are dropped, never executed

Everything runs on one host, so every client clock *is* the server clock.
That gives an independent ground truth: the local time a client logs when it
executes is directly comparable to the server's target timestamp.

Usage (netem needs root; baseline does not):
    python3 tests/run_scenarios.py baseline
    sudo python3 tests/run_scenarios.py all
"""

import argparse
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]

SCENARIOS = {
    "baseline": {"netem": None, "limit_ms": None, "spread_ms": 5,
                 "criterion": "all clients execute within +-5 ms of each other"},
    "symmetric": {"netem": "delay 50ms", "limit_ms": 15, "spread_ms": None,
                  "criterion": "RTT-based offset cancels the delay; execution within +-15 ms"},
    "jitter": {"netem": "delay 40ms 20ms", "limit_ms": 25, "spread_ms": None,
               "criterion": "rolling-average offset; execution within +-25 ms"},
    # "loss 5% burst 10%": netem has no 'burst' keyword. The closest literal form
    # is random loss of 5% with 10% correlation (consecutive losses cluster).
    "loss": {"netem": "loss random 5% 10%", "limit_ms": 15, "spread_ms": None,
             "criterion": "late commands are identified and dropped by clients"},
}

EXEC_RE = re.compile(r"executing event (\d+) at local time (\d+)")
DROP_RE = re.compile(r"event dropped")


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def apply_netem(iface, spec):
    # 'add' (not 'replace') fails if a root qdisc is already configured, so an
    # existing setup on the interface is never overwritten.
    res = sh(["tc", "qdisc", "add", "dev", iface, "root", "netem", *spec.split()])
    if res.returncode:
        raise SystemExit(f"tc qdisc add failed (existing root qdisc on {iface}?): "
                         f"{res.stderr.strip()}")
    return sh(["tc", "qdisc", "show", "dev", iface]).stdout.strip()


def remove_netem(iface):
    if "netem" in sh(["tc", "qdisc", "show", "dev", iface]).stdout:
        sh(["tc", "qdisc", "del", "dev", iface, "root"])


def drop_privileges_kwargs():
    """When run via sudo, start the app processes as the invoking user."""
    if os.geteuid() == 0 and "SUDO_UID" in os.environ:
        return {"user": int(os.environ["SUDO_UID"]), "group": int(os.environ["SUDO_GID"])}
    return {}


def parse_confirmations(server_log):
    """server2.py prints its `finished` dict ({seq: {addr: executed_at}}) on menu 1."""
    lines = [l for l in server_log.splitlines() if "{" in l]
    if not lines:
        return {}
    text = lines[-1]
    try:
        return ast.literal_eval(text[text.index("{"):text.rindex("}") + 1])
    except (ValueError, SyntaxError):
        return {}


def run_scenario(name, args, out_root):
    cfg = SCENARIOS[name]
    out = out_root / name
    out.mkdir(parents=True)
    priv = drop_privileges_kwargs()
    if priv:  # the launcher runs as the invoking user and creates out/clients
        os.chown(out, priv["user"], priv["group"])

    # Command plan: (seq, lead_ms, kind). The server numbers commands 1, 2, ...
    plan = []
    for i in range(1, args.commands + 1):
        late = name == "loss" and i % args.late_every == 0
        plan.append({"seq": i, "lead_ms": args.late_lead if late else args.lead,
                     "kind": "late" if late else "normal"})

    netem_state = None
    observe = args.warmup + args.commands * args.spacing + 4
    srv = launcher = None
    try:
        if cfg["netem"]:
            netem_state = apply_netem(args.iface, cfg["netem"])
        slog = (out / "server.log").open("w")
        srv = subprocess.Popen([sys.executable, "-u", "server2.py"], cwd=ROOT, text=True,
                               stdin=subprocess.PIPE, stdout=slog, stderr=subprocess.STDOUT,
                               **priv)
        time.sleep(0.5)
        if srv.poll() is not None:
            raise SystemExit(f"server2.py exited immediately; see {out / 'server.log'} "
                             "(is something else using UDP port 5677?)")
        launcher = subprocess.Popen(
            [sys.executable, "tests/launch_clients.py", "--clients", str(args.clients),
             "--duration", str(int(observe) + 1), "--output-dir", str(out / "clients")],
            cwd=ROOT, stdout=(out / "launcher.log").open("w"), stderr=subprocess.STDOUT, **priv)
        time.sleep(args.warmup)  # let every client complete several sync rounds

        for cmd in plan:
            srv.stdin.write("2\n")
            srv.stdin.flush()
            time.sleep(0.05)
            # server2.py sets target = its own time.time() + lead right after reading
            # this line; this timestamp is taken immediately before writing it.
            cmd["target_ms"] = int(time.time() * 1000) + cmd["lead_ms"]
            srv.stdin.write(f"{cmd['lead_ms']}\n")
            srv.stdin.flush()
            time.sleep(args.spacing - 0.05)

        time.sleep(2)  # confirmations in flight
        srv.stdin.write("1\n")
        srv.stdin.flush()
        time.sleep(1)
        launcher.wait(timeout=observe + 30)
    finally:
        if launcher and launcher.poll() is None:
            launcher.terminate()
            launcher.wait()
        if srv:
            srv.kill()
            srv.wait()
        if cfg["netem"]:
            remove_netem(args.iface)

    return evaluate(name, cfg, args, out, plan, netem_state)


def evaluate(name, cfg, args, out, plan, netem_state):
    confirms = parse_confirmations((out / "server.log").read_text())
    launcher_summary = json.loads((out / "clients" / "summary.json").read_text())
    targets = {c["seq"]: c["target_ms"] for c in plan}
    half_gap = args.spacing * 1000 / 2

    # Ground truth from client logs: assign each execution to the nearest target.
    rows, drops, unmatched = [], 0, 0
    for log in sorted((out / "clients").glob("C*.log")):
        client = log.stem
        for line in log.read_text(errors="replace").splitlines():
            if DROP_RE.search(line):
                drops += 1
            m = EXEC_RE.search(line)
            if not m:
                continue
            t = int(m.group(2))
            seq = min(targets, key=lambda s: abs(t - targets[s]))
            if abs(t - targets[seq]) > half_gap:
                unmatched += 1
                continue
            rows.append({"client": client, "seq": seq, "actual_ms": t,
                         "error_ms": t - targets[seq]})

    with (out / "executions.csv").open("w") as f:
        f.write("scenario,client,command_seq,target_ms,actual_ms,error_ms\n")
        for r in rows:
            f.write(f"{name},{r['client']},{r['seq']},{targets[r['seq']]},"
                    f"{r['actual_ms']},{r['error_ms']}\n")

    per_cmd, failures = [], []
    for cmd in plan:
        execs = [r for r in rows if r["seq"] == cmd["seq"]]
        clients_run = {r["client"] for r in execs}
        n_conf = len(confirms.get(cmd["seq"], {}))
        errs = [r["error_ms"] for r in execs]
        entry = {"seq": cmd["seq"], "kind": cmd["kind"], "lead_ms": cmd["lead_ms"],
                 "executions": len(execs), "clients_executed": len(clients_run),
                 "confirmations": n_conf}
        if errs:
            entry.update(min_error_ms=min(errs), max_error_ms=max(errs),
                         spread_ms=max(errs) - min(errs))
        per_cmd.append(entry)
        tag = f"seq {cmd['seq']}"

        if cmd["kind"] == "late":
            if execs:
                failures.append(f"{tag}: late command executed on {len(clients_run)} clients")
            if n_conf:
                failures.append(f"{tag}: late command confirmed by {n_conf} clients")
            continue
        if len(execs) != len(clients_run):
            failures.append(f"{tag}: duplicate executions")
        if name != "loss":
            # Without loss every client must execute and confirm every command.
            if len(clients_run) != args.clients:
                failures.append(f"{tag}: executed on {len(clients_run)}/{args.clients} clients")
            if n_conf != args.clients:
                failures.append(f"{tag}: {n_conf}/{args.clients} confirmations")
        if errs and cfg["spread_ms"] is not None and max(errs) - min(errs) > cfg["spread_ms"]:
            failures.append(f"{tag}: clients {max(errs) - min(errs)} ms apart "
                            f"(limit {cfg['spread_ms']})")
        if errs and cfg["limit_ms"] is not None:
            worst = max(errs, key=abs)
            if abs(worst) > cfg["limit_ms"]:
                failures.append(f"{tag}: error {worst} ms (limit +-{cfg['limit_ms']})")

    if unmatched:
        failures.append(f"{unmatched} executions could not be matched to any command")
    if launcher_summary["clients_with_tracebacks"]:
        failures.append(f"{launcher_summary['clients_with_tracebacks']} clients logged a traceback")

    late = [c for c in per_cmd if c["kind"] == "late"]
    normal = [c for c in per_cmd if c["kind"] == "normal"]
    all_errs = [r["error_ms"] for r in rows]
    if name == "loss":
        expected_late = len(late) * args.clients
        if drops == 0:
            failures.append("no client logged a dropped late command")
        if drops > expected_late:
            failures.append(f"{drops} drops logged but only {expected_late} late deliveries "
                            "possible: timely commands were dropped too")

    notes = []
    if name == "jitter":
        notes.append("Rolling-average offset is not observable from logs (clients do not log "
                     "their offset). main_client.py currently overwrites the offset with each "
                     "new sample; check the code before claiming this criterion.")
    if name == "loss":
        notes.append("Loss also hits sync and confirmation packets; normal commands that were "
                     "lost are reported, not failed.")

    summary = {
        "scenario": name, "netem": cfg["netem"], "qdisc": netem_state,
        "criterion": cfg["criterion"], "clients": args.clients,
        "commands": len(plan), "late_commands": len(late),
        "expected_pairs_normal": len(normal) * args.clients,
        "executions_normal": sum(c["executions"] for c in normal),
        "confirmations_normal": sum(c["confirmations"] for c in normal),
        "drops_logged": drops,
        "max_spread_ms": max((c.get("spread_ms", 0) for c in normal), default=None),
        "error_ms": None if not all_errs else {
            "min": min(all_errs), "median": statistics.median(all_errs),
            "max": max(all_errs),
            "p95_abs": sorted(map(abs, all_errs))[int(0.95 * (len(all_errs) - 1))]},
        "verdict": "FAIL" if failures else "PASS",
        "failures": failures, "notes": notes, "per_command": per_cmd,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("scenarios", nargs="+", choices=[*SCENARIOS, "all"])
    p.add_argument("--clients", type=int, default=50)
    p.add_argument("--commands", type=int, default=50, help="commands per scenario")
    p.add_argument("--lead", type=int, default=500, help="lead time in ms (RFC: 300-1000)")
    p.add_argument("--spacing", type=float, default=1.0, help="seconds between commands")
    p.add_argument("--warmup", type=float, default=5.0, help="seconds of sync before commands")
    p.add_argument("--late-every", type=int, default=5,
                   help="loss scenario: every Nth command is sent already expired")
    p.add_argument("--late-lead", type=int, default=-100,
                   help="loss scenario: lead of expired commands (negative = in the past)")
    p.add_argument("--iface", default="lo")
    args = p.parse_args()
    if args.spacing * 1000 < 2 * (abs(args.late_lead) + 100) or args.lead >= args.spacing * 1000:
        p.error("--spacing must comfortably exceed the lead times so executions can be matched")

    names = list(SCENARIOS) if "all" in args.scenarios else list(dict.fromkeys(args.scenarios))
    if any(SCENARIOS[n]["netem"] for n in names):
        if os.geteuid() != 0:
            p.error("netem scenarios need root: rerun with sudo (baseline runs without it)")
        if not shutil.which("tc"):
            p.error("tc (iproute2) is not installed")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_root = ROOT / "tests" / "results" / f"scenarios_{stamp}"
    out_root.mkdir(parents=True)
    results = []
    try:
        for n in names:
            print(f"== {n}: netem {SCENARIOS[n]['netem'] or 'none'} "
                  f"({args.clients} clients, {args.commands} commands)", flush=True)
            s = run_scenario(n, args, out_root)
            results.append(s)
            print(f"   {s['verdict']}  executions {s['executions_normal']}/"
                  f"{s['expected_pairs_normal']}  confirmations {s['confirmations_normal']}  "
                  f"error {s['error_ms']}  drops {s['drops_logged']}", flush=True)
            for f in s["failures"][:10]:
                print(f"     - {f}")
            if len(s["failures"]) > 10:
                print(f"     ... {len(s['failures']) - 10} more in summary.json")
    finally:
        remove_netem(args.iface) if os.geteuid() == 0 else None
        (out_root / "results.json").write_text(json.dumps(
            [{k: s[k] for k in ("scenario", "netem", "verdict", "failures", "error_ms",
                                "max_spread_ms", "executions_normal", "expected_pairs_normal",
                                "confirmations_normal", "drops_logged", "notes")}
             for s in results], indent=2) + "\n")
        if "SUDO_UID" in os.environ and os.geteuid() == 0:
            uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
            for path in [out_root, *out_root.rglob("*")]:
                os.chown(path, uid, gid)
        print(f"Results: {out_root}")
    return 0 if results and all(s["verdict"] == "PASS" for s in results) else 1


if __name__ == "__main__":
    sys.exit(main())
