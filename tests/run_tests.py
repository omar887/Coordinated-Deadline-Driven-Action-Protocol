import json
import os
import statistics
import subprocess
import time
from datetime import datetime

CLIENTS = 50
COMMANDS = 50
LEAD_MS = 500  # normal commands execute 500 ms after they are sent
LATE_MS = -100  # in the loss scenario, every 5th command is sent already expired

# scenario name, netem settings
SCENARIOS = [
    ["baseline", ""],
    ["symmetric", "delay 50ms"],
    ["jitter", "delay 40ms 20ms"],
    ["loss", "loss random 5% 10%"],
]

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def is_late(scenario, seq):
    return scenario == "loss" and seq % 5 == 0


def run_scenario(scenario, netem, folder):
    if netem != "":
        os.system("tc qdisc add dev lo root netem " + netem)

    processes = []
    try:
        server_log = open(folder + "/server.log", "w")
        server = subprocess.Popen(["python3", "-u", "server2.py"], cwd=PROJECT, text=True,
                                  stdin=subprocess.PIPE, stdout=server_log, stderr=server_log)
        processes.append(server)

        # run the client scripts for the scenario 
        for i in range(1, CLIENTS + 1):
            client_log = open(folder + "/client" + str(i) + ".log", "w")
            client = subprocess.Popen(["python3", "-u", "main_client.py"], cwd=PROJECT,
                                      stdout=client_log, stderr=client_log)
            processes.append(client)

        time.sleep(5)  # let the clients sync their clocks

        for seq in range(1, COMMANDS + 1):
            if is_late(scenario, seq):
                lead = LATE_MS
            else:
                lead = LEAD_MS
            server.stdin.write("2\n" + str(lead) + "\n")  # server menu: 2 = send command, then lead
            server.stdin.flush()
            time.sleep(1)

        time.sleep(2)  # let the last command execute

    finally:  # always stop everything and remove netem, even after an error
        for process in processes:
            process.kill()
        if netem != "":
            os.system("tc qdisc del dev lo root")


def read_server_log(folder):
    targets = {}  # command seq -> time the server wants it executed
    for line in open(folder + "/server.log"):
        if "sending event" in line:
            # ...sending event 3 seq=5 execute at 1797967807994
            words = line.split("sending event")[1].split()
            seq = int(words[1].replace("seq=", ""))
            targets[seq] = int(words[-1])
    return targets


def read_client_logs(folder, targets):
    executions = {}  # command seq -> list of times the clients executed it
    for seq in targets:
        executions[seq] = []
    offsets = []
    rtts = []
    misses = 0

    sync_csv = open(folder + "/sync.csv", "w")
    sync_csv.write("client,time_ms,rtt_ms,clock_offset_ms\n")

    for i in range(1, CLIENTS + 1):
        for line in open(folder + "/client" + str(i) + ".log"):
            words = line.split()

            # executing event 3 seq=5 at local time 1797967807994
            if line.startswith("executing event"):
                seq = int(words[3].replace("seq=", ""))
                executions[seq].append(int(words[-1]))

            # sync seq=1 t1=.. t2=.. t3=.. t4=.. rtt=.. offset=..
            elif line.startswith("sync"):
                t4 = words[5].replace("t4=", "")
                rtt = int(words[6].replace("rtt=", ""))
                offset = int(words[7].replace("offset=", ""))
                rtts.append(rtt)
                offsets.append(offset)
                sync_csv.write("client" + str(i) + "," + t4 + "," + str(rtt) + "," + str(offset) + "\n")

            # event dropped, received after planned time. seq=10 late_by_ms=100
            elif line.startswith("event dropped"):
                misses += 1

    sync_csv.close()
    return executions, offsets, rtts, misses


def main():
    if os.geteuid() != 0:
        print("netem needs root: sudo python3 tests/run_tests.py")
        return

    folder = PROJECT + "/tests/results/" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    report = []

    for scenario, netem in SCENARIOS:
        print("Running " + scenario + "...")
        os.makedirs(folder + "/" + scenario)
        run_scenario(scenario, netem, folder + "/" + scenario)
        targets = read_server_log(folder + "/" + scenario)
        executions, offsets, rtts, misses = read_client_logs(folder + "/" + scenario, targets)

        divergence = []  # per command: latest execution - earliest execution
        worst_error = 0  # largest distance from the target time, in ms
        executed = 0
        expected = 0
        late_executed = 0
        for seq in targets:
            times = executions[seq]
            if is_late(scenario, seq):
                late_executed += len(times)
                continue
            expected += CLIENTS
            executed += len(times)
            if len(times) > 0:
                divergence.append(max(times) - min(times))
            for t in times:
                worst_error = max(worst_error, abs(t - targets[seq]))

        if scenario == "baseline":
            passed = max(divergence) <= 5
        elif scenario == "symmetric":
            passed = worst_error <= 15
        elif scenario == "jitter":
            passed = worst_error <= 25
        else:
            passed = misses > 0 and late_executed == 0
        if scenario != "loss" and executed != expected:
            passed = False  # without packet loss, every client must execute every command

        print("  PASS" if passed else "  FAIL")
        report.append({
            "scenario": scenario,
            "netem": netem,
            "passed": passed,
            "executed": executed,
            "expected": expected,
            "worst_execution_error_ms": worst_error,
            "execution_divergence_ms": divergence,  # one value per command
            "calculated_clock_offset_ms": {"mean": statistics.mean(offsets), "min": min(offsets), "max": max(offsets)},
            "deadline_miss_count": misses,
            "rtt_variance_ms2": statistics.pvariance(rtts),
        })

    with open(folder + "/results.json", "w") as f:
        json.dump(report, f, indent=2)

    if "SUDO_USER" in os.environ:  # give the results folder back to you instead of root
        os.system("chown -R " + os.environ["SUDO_USER"] + " " + folder)

    print("Results: " + folder + "/results.json")


main()
