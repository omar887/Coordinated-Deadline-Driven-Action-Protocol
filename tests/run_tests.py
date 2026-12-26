"""Run inside an isolated Linux network namespace. See tests/README.md."""
import argparse
from datetime import datetime
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = 50
COMMANDS = 50
INTERVAL = 0.20
LOSS = "loss gemodel 4.736842% 90% 100% 0%"
SCENARIOS = {
    "baseline": "",
    "symmetric": "delay 50ms",
    "jitter": "delay 40ms 20ms seed {seed}",
    "loss": LOSS + " seed {seed}",
    "asymmetric": "",
}


def network(command, log):
    print(command, file=log, flush=True)
    subprocess.run(command.split(), stdout=log, stderr=log, check=True)


def setup(name, seed, log):
    if name == "asymmetric":
        network("tc qdisc add dev lo root handle 1: prio bands 3", log)
        for band, direction, delay in [(1, "dport", 20), (2, "sport", 60)]:
            network(f"tc qdisc add dev lo parent 1:{band} handle {band}0: netem delay {delay}ms", log)
            network(f"tc filter add dev lo parent 1: protocol ip prio {band} u32 "
                    f"match ip {direction} 5677 0xffff flowid 1:{band}", log)
        network("tc filter show dev lo parent 1:", log)
    elif name != "baseline":
        options = SCENARIOS[name].format(seed=seed)
        network("tc qdisc add dev lo root netem " + options, log)
    network("tc qdisc show dev lo", log)


def issue(server, count, lead):
    for _ in range(count):
        server.stdin.write(f"2\n{lead}\n")
        server.stdin.flush()
        time.sleep(INTERVAL)
    time.sleep(1.2)


def experiment(name, seed, work, log):
    processes = []
    with open(work / "capture.log", "w") as capture_log:
        capture = subprocess.Popen(["tcpdump", "-i", "lo", "-nn", "-s", "0", "-B", "8192",
                                    "-U", "-w", str(work / "traffic.pcap"), "udp", "port", "5677"],
                                   stderr=capture_log)
        try:
            time.sleep(0.3)
            if capture.poll() is not None:
                raise RuntimeError("tcpdump failed to start")
            for i in range(CLIENTS + 1):
                script = "main_client.py" if i else "server2.py"
                filename = f"client{i}.log" if i else "server.log"
                with open(work / filename, "w") as out:
                    proc = subprocess.Popen([sys.executable, "-B", "-u", script], cwd=ROOT,
                                            stdin=subprocess.PIPE, stdout=out, stderr=out, text=True)
                processes.append(proc)
                time.sleep(0.01 if i else 0.1)

            server = processes[0]
            time.sleep(3)
            for i in range(1, CLIENTS + 1):
                if (work / f"client{i}.log").read_text().count("sync ") < 8:
                    raise RuntimeError(f"client {i} failed to synchronize")
            issue(server, COMMANDS, 500)

            if name == "loss":
                # A valid command arrives late through the network, even with a good clock.
                network("tc -s qdisc show dev lo", log)
                network(f"tc qdisc change dev lo root netem delay 400ms {LOSS} seed {seed}", log)
                network("tc qdisc show dev lo", log)
                time.sleep(1)
                issue(server, 5, 300)

            server.stdin.write("1\n")
            server.stdin.flush()
            time.sleep(0.4)
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("An application stopped early")
            if "verification complete" not in (work / "server.log").read_text():
                raise RuntimeError("Server verification missing")
        finally:
            for p in processes:
                p.terminate()
            for p in processes:
                p.wait()
            time.sleep(0.25)
            capture.send_signal(signal.SIGINT)
            if capture.wait() != 0:
                raise RuntimeError("Capture failed")


def run(name, seed, folder):
    folder.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp, open(folder / "network.txt", "w") as log:
        work = Path(tmp)
        print(platform.platform(), sys.version, f"seed={seed}", file=log)
        network("tc -V", log)
        network("tcpdump --version", log)
        try:
            setup(name, seed, log)
            experiment(name, seed, work, log)
            network("tc -s qdisc show dev lo", log)
        finally:
            if name != "baseline" and "noqueue" not in subprocess.check_output(
                    ["tc", "qdisc", "show", "dev", "lo"], text=True):
                network("tc qdisc del dev lo root", log)
            with tarfile.open(folder / "logs.tar.gz", "w:gz", compresslevel=2) as archive:
                for path in sorted(work.glob("*.log")):
                    archive.add(path, arcname=path.name)
            if (work / "traffic.pcap").exists():
                shutil.copyfile(work / "traffic.pcap", folder / "traffic.pcap")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--seed", type=int, default=36101)
    parser.add_argument("--output", type=Path, default=ROOT / "tests/results" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
    args = parser.parse_args()
    if len(subprocess.check_output(["ip", "-o", "link"]).splitlines()) != 1:
        sys.exit("Use sudo unshare -n python3 tests/run_tests.py in a fresh namespace.")
    subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
    if "noqueue" not in subprocess.check_output(["tc", "qdisc", "show", "dev", "lo"], text=True):
        sys.exit("Expected a clean loopback interface")
    print("Results:", args.output, flush=True)
    for seed in range(args.seed, args.seed + args.runs):
        for name in SCENARIOS:
            print(datetime.now().isoformat(timespec="seconds"), name, seed, flush=True)
            run(name, seed, args.output / name / str(seed))
    for script in ("analyze.py", "check_pcaps.py"):
        subprocess.run([sys.executable, "-B", script, str(args.output.resolve())],
                       cwd=ROOT / "tests", check=True)


if __name__ == "__main__":
    main()
