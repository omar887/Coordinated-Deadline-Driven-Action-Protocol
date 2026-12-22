# Test scenarios & acceptance criteria

Target: `server2.py` and `main_client.py` (with `sending.py`,
`executor_receive.py`, `executor.py`, `shared.py`).

| Scenario | `netem` | Acceptance criteria |
|---|---|---|
| Baseline (LAN) | none | All clients execute within ±5 ms of each other. |
| Symmetric delay | `delay 50ms` | RTT calculation correctly offsets the delay; execution remains within ±15 ms. |
| High jitter | `delay 40ms 20ms` | Clients use a rolling average for clock offsets; execution remains within ±25 ms. |
| Bursty loss | `loss random 5% 10%` | Late packets (arriving after the deadline) are identified and dropped by clients. |

## Running

```bash
python3 tests/run_scenarios.py baseline        # no netem, no root needed
sudo python3 tests/run_scenarios.py all        # all four scenarios
sudo python3 tests/run_scenarios.py jitter --clients 4 --commands 20
```

The runner starts the real `server2.py`, launches the clients with
`launch_clients.py` (50 by default), waits 5 s for clock sync, then drives the
server menu (`2`, lead) to send 50 commands, 1 s apart with a 500 ms lead.
At the end it sends `1` to collect the server's confirmations. Under sudo,
the server and clients still run as your user; only `tc` runs as root.
The exit code is 0 only if every selected scenario passes.

Results go to `tests/results/scenarios_<UTC time>/`:

- `results.json`: verdict, failures and error statistics for each scenario
- `<scenario>/summary.json`: the same plus per-command executions, confirmations and spread
- `<scenario>/executions.csv`: one row per client execution (target, actual, error)
- `<scenario>/server.log`, `<scenario>/clients/C01.log`… : raw output

## How it is measured

- **netem on `lo`:** loopback packets pass one egress qdisc, so the impairment
  applies to each direction separately. With `delay 50ms`, client→server and server→client
  are each delayed 50 ms (RTT 100 ms). Loss also hits sync and confirmation
  packets. The qdisc is removed when the run ends, even after an error. While a
  scenario runs, **all** loopback traffic on the machine is impaired.
  The runner refuses to start if `lo` already has a root qdisc.
- **Ground truth:** all processes share one host clock, so the local time a
  client logs at execution (`executing event … at local time X`) is the true
  execution time in server time. `error = actual − target`. The target is
  taken just before the lead is written to the server's stdin, so it may be
  slightly early (about 1 ms or less). Executions are matched to commands by
  the nearest target.
- **Baseline:** for each command, all clients execute and confirm, and
  `max(actual) − min(actual) ≤ 5 ms` (the conservative reading of "±5 ms of each other").
- **Symmetric delay / jitter:** for each command, all clients execute and confirm, and
  `|error| ≤ 15 ms` / `≤ 25 ms`. A wrong RTT/offset calculation shows up as
  an error of about the one-way delay (≈50 ms).
- **Rolling average (jitter):** clients do not log their offset, so this part
  cannot be checked from the logs and is flagged in `notes`. Currently,
  `main_client.py` overwrites the offset with each new sample, so it does not
  meet this part of the criterion until a rolling average is added.
- **Bursty loss:** `loss 5% burst 10%` isn't valid `tc` syntax. The runner uses
  `loss random 5% 10%` (5% loss, 10% correlation, so losses cluster).
  Loss on its own never makes a delivered packet late, so every 5th command is
  sent already expired (lead −100 ms). Pass requires: no expired command
  executes or is confirmed; at least one drop is logged; there are no more drops
  than expired deliveries (so timely commands aren't wrongly dropped); and
  every timely command that arrived executes within ±15 ms. Lost commands are
  reported but not counted as failures.

`launch_clients.py` can still be used alone to start N clients against a
manually operated server (`python tests/launch_clients.py --clients 50 --duration 120`).
