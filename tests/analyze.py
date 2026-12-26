"""Rebuild CSVs and results from the application logs without rerunning netem."""
from collections import deque
from pathlib import Path
from statistics import mean, median, pvariance
import csv
import json
import sys
import tarfile

from run_tests import CLIENTS, COMMANDS, SCENARIOS


def save(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def analyze(folder):
    scenario = folder.parent.name
    loss = scenario == "loss"
    total = COMMANDS + (5 if loss else 0)
    targets, replies, verified = {}, {}, {}
    sync, actions, commands = [], [], []
    checks = []
    with tarfile.open(folder / "logs.tar.gz") as archive:
        def read(name):
            text = archive.extractfile(name).read().decode()
            if "Traceback" in text:
                raise ValueError(f"{folder}/{name} contains an exception")
            return text.splitlines()

        for line in read("server.log"):
            words = line.split()
            if line.startswith("epoch_ms "):
                server_epoch = int(words[1])
            if line.startswith("command "):
                seq, target, count, lead = map(int, words[1:])
                targets[seq] = target
                checks.append(count == CLIENTS and lead == (500 if seq <= COMMANDS else 300))
            elif line.startswith("confirm "):
                seq, port, local, reported = map(int, words[1:])
                replies[seq, port] = (local, reported)
            elif line.startswith("verification "):
                if words[1].startswith("seq="):
                    fields = dict(w.split("=") for w in words[1:])
                    verified[int(fields["seq"])] = fields
        if sorted(targets) != list(range(1, total + 1)) or verified.keys() != targets.keys():
            raise ValueError(f"{folder} incomplete server log")

        for client in range(1, CLIENTS + 1):
            samples = deque(maxlen=8)
            events = {}
            port = None
            for line in read(f"client{client}.log"):
                fields = line.split()
                if line.startswith("epoch_ms "):
                    client_epoch = int(fields[1])
                if line.startswith("port "):
                    port = int(fields[1])
                elif line.startswith("sync "):
                    seq, t1, t2, t3, t4, rtt = map(int, fields[1:7])
                    raw, offset = float(fields[7]), int(fields[8])
                    samples.append(raw)
                    checks.append(rtt == t4-t1-(t3-t2) and raw == (t2-t1+t3-t4)/2
                                  and offset == round(mean(samples)))
                    sync.append(dict(client=client, seq=seq, t1=t1, t2=t2, t3=t3, t4=t4,
                                     rtt_ms=rtt, raw_ms=raw, offset_ms=offset))
                elif line.startswith(("executed ", "dropped ")):
                    seq = int(fields[1])
                    checks.append(seq not in events and seq in targets)
                    events[seq] = fields
            checks.append(port is not None and len(samples) == 8)
            for seq, target in targets.items():
                row = events.get(seq)
                status = "missing"
                received = offset = local = reported = error = None
                reply = replies.get((seq, port))
                if row:
                    received, offset = map(int, row[2:4])
                    if row[0] == "executed":
                        status = "executed"
                        local, reported = map(int, row[4:])
                        # All processes share the WSL host clock. Keep this independent
                        # of the client's own, potentially biased, offset estimate.
                        error = local + server_epoch - client_epoch - target
                        checks.append(reported == local + offset and received + offset <= target)
                    else:
                        status = row[4]
                        checks.append(status == "deadline_miss" and received + offset > target)
                if reply:
                    checks.append(reply == (local, reported))
                actions.append(dict(client=client, port=port, seq=seq, target_ms=target,
                                    received_ms=received, offset_ms=offset, local_ms=local,
                                    reported_ms=reported, reference_offset_ms=server_epoch-client_epoch,
                                    error_ms=error, status=status,
                                    confirmed=int(reply is not None)))

    for seq, target in targets.items():
        group = [a for a in actions if a["seq"] == seq]
        times = [a["error_ms"] for a in group if a["error_ms"] is not None]
        reports = [a["reported_ms"] for a in group if a["confirmed"]]
        v = verified[seq]
        checks.append(int(v["confirmed"]) == len(reports) and int(v["missing"]) == CLIENTS-len(reports))
        if reports:
            checks.append(float(v["variance_ms2"]) == pvariance(reports)
                          and int(v["spread_ms"]) == max(reports)-min(reports)
                          and int(v["worst_ms"]) == max(abs(t-target) for t in reports))
        commands.append(dict(seq=seq, target_ms=target, executed=len(times), confirmed=len(reports),
                             dropped=sum(a["status"] == "deadline_miss" for a in group),
                             divergence_ms=max(times)-min(times) if times else None,
                             variance_ms2=pvariance(times) if times else None,
                             mean_error_ms=mean(times) if times else None,
                             server_success=v["success"]))

    save(folder / "sync.csv", sync)
    save(folder / "actions.csv", actions)
    save(folder / "commands.csv", commands)
    normal = [a for a in actions if a["seq"] <= COMMANDS]
    probes = [a for a in actions if a["seq"] > COMMANDS and a["received_ms"] is not None]
    errors = [a["error_ms"] for a in normal if a["error_ms"] is not None]
    samples = [s for s in sync if s["t4"] <= targets[COMMANDS]]
    offsets = [s["offset_ms"] for s in samples]
    rtts = [s["rtt_ms"] for s in samples]
    changes = []
    for client in range(1, CLIENTS + 1):
        estimates = [s["offset_ms"] for s in samples if s["client"] == client]
        changes.append(estimates[-1] - estimates[0])
    valid = [c for c in commands[:COMMANDS] if c["executed"]]
    confirmed = sum(a["confirmed"] for a in normal)
    worst = max(map(abs, errors))
    spread = max(c["divergence_ms"] for c in valid)
    misses = sum(c["dropped"] for c in commands)
    received = sum(a["received_ms"] is not None for a in actions)
    checks.append(len(replies) == confirmed and all(c["executed"] >= 4 for c in valid)
                  and len(valid) == COMMANDS)
    if not loss:
        checks.append(len(errors) == confirmed == COMMANDS * CLIENTS)
    if scenario == "baseline":
        checks.append(spread <= 5 and worst <= 15)
    elif scenario == "symmetric":
        checks.append(worst <= 15 and 90 <= mean(rtts) <= 110)
    elif scenario == "jitter":
        checks.append(worst <= 25)
    elif loss:
        checks.append(len(probes) > 0 and all(a["status"] == "deadline_miss" for a in probes)
                      and all(c["dropped"] > 0 for c in commands[COMMANDS:]))
    label = "MEASURED" if scenario == "asymmetric" else "PASS"
    return dict(scenario=scenario, seed=int(folder.name), result=label if all(checks) else "FAIL",
                executed=len(errors), confirmed=confirmed, worst_error_ms=worst, max_spread_ms=spread,
                errors_over_15=sum(abs(e) > 15 for e in errors), mean_error_ms=mean(errors),
                mean_variance_ms2=mean(c["variance_ms2"] for c in valid),
                mean_rtt_ms=mean(rtts), rtt_variance_ms2=pvariance(rtts),
                mean_offset_ms=mean(offsets), min_offset_ms=min(offsets), max_offset_ms=max(offsets),
                mean_offset_change_ms=mean(changes), probe_received=len(probes),
                deadline_misses=misses, received=received, drop_pct=100*misses/received,
                server_successes=sum(c["server_success"] == "True" for c in valid))


def main(root):
    rows, summary = [], []
    for scenario in SCENARIOS:
        group = []
        for folder in sorted((root / scenario).glob("*/")):
            if not folder.is_dir():
                continue
            row = analyze(folder)
            group.append(row)
            print(scenario, folder.name, row["result"], "worst", row["worst_error_ms"],
                  "spread", row["max_spread_ms"], "drops", row["deadline_misses"], flush=True)
        rows.extend(group)
        for metric in list(group[0])[3:]:
            data = [r[metric] for r in group]
            summary.append(dict(scenario=scenario, runs=len(group), metric=metric,
                                minimum=min(data), median=median(data), maximum=max(data)))
    save(root / "runs.csv", rows)
    save(root / "summary.csv", summary)
    (root / "results.json").write_text(json.dumps(rows, indent=2) + "\n")
    if any(row["result"] == "FAIL" for row in rows):
        sys.exit("One or more acceptance checks failed. See runs.csv.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
