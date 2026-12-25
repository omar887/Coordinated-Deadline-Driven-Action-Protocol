# Tests

```bash
sudo python3 tests/run_tests.py
```

Runs the real `server2.py` with 50 `main_client.py` clients through four
scenarios (about 4 minutes), using `tc netem` on the loopback interface. Each
scenario sends 50 commands, one per second, each with a 500 ms lead.

| Scenario | netem | Acceptance criteria |
|---|---|---|
| Baseline (LAN) | none | All clients execute within ±5 ms of each other. |
| Symmetric delay | `delay 50ms` | RTT calculation correctly offsets the delay; execution within ±15 ms. |
| High jitter | `delay 40ms 20ms` | Clients use a rolling average for clock offsets; execution within ±25 ms. |
| Bursty loss | `loss random 5% 10%` | Late packets (arriving after the deadline) are identified and dropped by clients. |

Results go to `tests/results/<date_time>/`:

- `results.json`: the pass/fail result and the four metrics for each scenario:
  `execution_divergence_ms` (one value per command), `calculated_clock_offset_ms`
  (mean/min/max), `deadline_miss_count`, `rtt_variance_ms2`
- `<scenario>/sync.csv`: every RTT and clock offset each client calculated
- `<scenario>/client01.log`…, `server.log`: raw output
