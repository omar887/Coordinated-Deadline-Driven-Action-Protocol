# CDDAP Phase 2 review against CSE361

**Historical review.** This checklist describes the build before the December 26 fixes. See the [updated RFC](Network_RFC.pdf) and [current measurements](../tests/results/2026-12-26_06-20-46/runs.csv) for the revised implementation.

Reviewed commit `9388429` against **CSE361 Project Description (1) (1).pdf**, Fall 2026. Page numbers below refer to that brief unless marked RFC. Scope covers the current Python files, [team RFC](Network_RFC.pdf), [test runner](../tests/run_tests.py) and saved repository evidence. Files submitted separately to the LMS are outside this review.

**Verdict.** The implementation demonstrates the core protocol. Baseline and symmetric delay meet the numerical checks in the best documented run. The jitter algorithm, server verification, asymmetric-delay measurements and evidence requirements remain incomplete. The four green results describe the runner's checks only.

## 1. What to keep and what to change

| Issue | Decision and reason |
|---|---|
| Packet format, pp. 6–7, 10 | **Keep the code's layout.** The assignment gives examples and requires timestamps, a sequence and an action. It does not mandate 4-bit fields. `!BHBIQQQ` uses 8/16/8/32/64/64/64 bits at byte offsets 0/1/3/4/8/16/24. The complete 32-byte UDP payload fits the 256-byte limit. RFC §3 currently totals 30 bytes. |
| Time units, p. 6 | **Correct the RFC to milliseconds** for the tested build. Microseconds are an example. Integer Unix milliseconds are consistent across these programs. Document resolution and rounding. Changing to microseconds would require both endpoints, tests and another round of measurements. |
| Version and IDs, pp. 6, 11 | Keep an explicit version field. Clients write 1, servers write 2. Choose one protocol version for both or explain and implement compatibility. The command sequence increments correctly. In [sending.py](../sending.py#L5) the sync counter never advances. Three calls returned 1, 1, 1. Increment it and match replies to outstanding requests to avoid accepting stale estimates. The brief does not prescribe a numbering scheme. |
| Timing exchange, p. 6 | **Keep** the periodic exchange and formulas in [main_client.py](../main_client.py#L25). RTT removes server processing time. The offset estimates server minus local time, assuming symmetric path delays. Periodic requests run about every 250 ms. Repeated replies are sent. The brief does not require a 5-second interval. |
| High jitter, p. 7 | **Change the code.** The acceptance row requires both rolling averaging and ±25 ms timing. Currently each sample replaces the previous one. Average recent valid offsets per client before scheduling, document warm-up, and log raw and filtered values. A window of eight samples is one design option, not a course requirement. An average calculated after an experiment cannot affect execution. |
| Deadline and queue, p. 6 | **Keep** one shared absolute target, per-client UDP sends, a queue and the conversion `local_target = server_target - offset`. Sending the same command by unicast to each client serves the stated broadcast function. No specific IP broadcast address is prescribed. Keep the 500 ms default. |
| Execution and confirmation, p. 6 | **Change the code to match the brief.** [executor.py](../executor.py#L15) prints a local time, then reads the clock again after I/O and adds a potentially changed offset. The brief asks for the exact local execution timestamp. Read it once at action start and use the same value in the log and confirmation. One compatible layout change is to put local time in T1, the corresponding server-time estimate in T2 and leave T3 zero. Document the offset used, sign and units. Both are absolute unsigned timestamps. |
| Server verification, p. 6 | [server2.py](../server2.py#L23) stores one value per address and sequence. It never computes variance. Retain the target and expected client set per sequence. Compare normalized times in one clock frame and report execution variance, spread, target errors and missing replies. Variance has units ms². Spread is max minus min in ms. Avoid treating a missing confirmation as proof of a deadline miss. |
| Late packets, pp. 6–7 | **Partly correct.** Expired actions are discarded and logged. The test happens after queuing, so a command that arrived on time can be labeled as arriving late. The worker drops equality too (`late_by_ms=0`). Capture receive time and the offset used at receipt. Distinguish arrival after deadline, late scheduling and late wake-up. At exact equality the stated target has been reached. Handle it explicitly. |
| Lead and client count, pp. 6–7 | 300–1,000 ms and at least four participants are operating constraints. The brief does not explicitly require rejecting every smaller demo at startup. Validate normal leads and avoid declaring success with fewer than four participants. Isolate deliberately expired input in a negative test. **50 refers to commands**, not a mandatory count of clients. The current 50 clients exceed the minimum. |
| Error cases, p. 9 | [main_client.py](../main_client.py#L22) treats an action before first sync as a timing reply, and after sync queues any non-response. Dispatch by explicit type, require a valid offset and check packet length before unpacking on both sides. Wrong lengths can stop either receive loop. Validate sender, version and supported event. These are concrete fixes for the general error-handling requirement. |
| Portability, pp. 1, 6, 8 | The application uses standard Python sockets and serialization. Linux is appropriate for the netem harness. [shared.py](../shared.py#L11) fixes the server to loopback. Expose a host setting for distributed tests. The current loopback measurements share one OS clock and cannot demonstrate independent machine clock drift. |

Authentication, backup servers, retransmissions, hardware timestamps, a particular smoothing window and duplicate suppression are possible improvements. The Project 3 checklist does not individually mandate them. Explain the actual loss and reordering policy, including limitations. Avoid retrying stale actions.

## 2. What the measurements establish

The [15:09:59 run](../tests/results/2026-12-25_15-09-59/results.json) matches RFC p. 8. I checked client/sequence uniqueness, drops, sync arithmetic, CSV rows, offset summaries, RTT variance, target errors and spreads against the raw logs.

| Scenario | Observations | Assessment |
|---|---|---|
| Baseline | 2,500/2,500 executed, worst target error 4 ms, maximum spread 4 ms | Meets the conservative 5 ms spread check and ±15 ms target bound. |
| Symmetric | 2,500/2,500 executed, worst error 5 ms, spread 4 ms, mean RTT 100.75 ms | Consistent with 50 ms each direction. Meets ±15 ms. |
| High jitter | 2,500/2,500 executed, worst error 21 ms, spread up to 38 ms | Meets ±25 ms against target. **Rolling average missing.** 110 executions (4.4%) exceeded ±15 ms. Spread exceeded 25 ms on 48 of 50 commands. A spread threshold and a per-client target threshold are different tests. |
| Loss | 1,985/2,000 ordinary executions, 499/500 intentionally expired opportunities logged as drops, zero expired executions | Good evidence for rejecting expired inputs. 15 normal outcomes and one expired outcome (client 28, command 20) are absent. No packet trace establishes why. |

The [earlier run](../tests/results/2026-12-25_14-45-24/results.json) also has internally consistent sync data, spreads and execution/drop counts. Its server logs contain **zero recorded targets**. The earlier runner estimated deadlines before writing to the server menu. Commit `49c0955` switched to actual server targets. Keep the measurement methods separate. The December 10 smoke checks belong to an older implementation.

**Additional local check.** On Windows I restricted the server bind to localhost in memory and ran four client processes with the current source. One 500 ms lead produced four confirmations, with reported errors of 0, 0, +1 and +2 ms. All four dropped a −100 ms input. In a separate controlled worker check, changing offset from +10 to −10 during sleep produced a local log of 1,500 and a transmitted T1 of 1,490. Another check at equality reported a drop with zero lateness. These are small functional checks, separate from the required Linux measurements.

### What the current pass logic omits

- [The runner](../tests/run_tests.py#L134) derives expected counts from whichever targets appear in the log. Require exactly 50 command IDs and verify each expected client/sequence pair. Aggregate totals can conceal a duplicate and a missing execution. The saved latest run did contain all 50 targets per scenario.
- It reads client execution lines, not confirmed server outcomes. Comparing local times directly is reasonable on one host. For separate clocks retain raw local time and compare normalized times, with independent timing evidence where available.
- The loss check only requires at least one logged drop and no execution of the ten intentionally expired sequences. Forty valid commands plus ten already expired commands do not demonstrate 50 normally scheduled actions under loss. The cleanest experiment is 50 valid commands under loss plus separate forced-late probes, including a valid future deadline delivered late.
- The brief's `loss 5% burst 10%` is ambiguous. The implemented `loss random 5% 10%` uses the optional correlation parameter. The [Linux netem manual](https://man7.org/linux/man-pages/man8/tc-netem.8.html) lists separate state and Gilbert–Elliott models. Document the chosen interpretation and confirm the intended model before claiming exact equivalence.
- [Setup and cleanup](../tests/run_tests.py#L28) ignore command status. A failed setup can leave an experiment mislabeled and cleanup may remove an existing root rule. Run in an isolated test environment, check setup, record the active configuration and remove only rules successfully created by the run.

## 3. Evidence still needed

| Brief | Repository evidence and remaining work |
|---|---|
| pp. 1, 7, 9 — packet evidence | Log every send and receive with timestamp, direction, endpoint, type and sequence. Record **real pcaps from at least two runs per scenario** and include an annotated excerpt. No original experiment captures were found. The reconstructed practice file is a learning aid only. |
| pp. 1, 7 — repetitions | Two saved December 25 reports use different target methods. Repeat each measurement at least five times on the final build. Report min/median/max and explain variance. A set of 50 commands within a single run does not establish repeatability across runs. |
| pp. 6–7 — additional experiment | No asymmetric-delay experiment was found. Page 6 explicitly asks for it even though the table has four rows. Measure the effect of unequal directional delays on estimated offset, drift over time, execution variance and late-drop rate. No extra numeric threshold is specified. |
| pp. 6–7, 9 — raw data and analysis | The eight `sync.csv` files contain RTT and offset over time. Execution timestamps remain in text logs. Export per-command/client execution CSVs with target, actual time, status and known offsets. Graph divergence and timing over time. Report drop rate with a stated denominator. Distinguish absent events from observed late arrivals. Plotting is a Project 3 deliverable and required in the final report. |
| pp. 1, 8–10 — reproducibility | The script has the profile strings but no deterministic seeds. Save seeds, exact commands, directions and setup results. Include full setup/removal commands and the environment in the README. Correct [tests/README.md](../tests/README.md) on the negative leads, rolling average and actual log names. |
| pp. 9–11 — Mini-RFC | Update §§3–7 with actual packing, offsets, units, sync cadence, menu, timing math including RTT, buffering, error recovery, server lifetime and verification. Explain timing choices, measurement methods, exact netem commands and OS alternatives. Include a decoded trace and pcap excerpt. Add references and justify at least two genuinely original mechanisms or field definitions. Originality cannot be certified from the repository alone. |

**Page limits conflict.** Project 3 p. 7 gives ≤4 pages. Page 9 asks for updated §§4–7 in Phase 2 and 5–8 pages for the final Mini-RFC. The team PDF has 10 physical pages. Clarify cover/appendix counting and the applicable phase limit with the instructor. A concise four-page Phase 2 document is the conservative choice.

**Phase 3 is separate.** Page 9 also lists a 6–8 page report, 8–10 slides, a final demo of at most 10 minutes with its link in README.txt, the final Mini-RFC, history and reproducible scripts. Those later deliverables are not Phase 2 omissions.
