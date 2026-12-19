# Project 3: requirements from the course description

Scope: testing `server2.py`, `main_client.py`, and the supporting client modules.
This supplements TC01-TC50; it does not change application code or claim tests
have passed. The PDF is requirements evidence supplied for this review. Its
submission instructions are recorded as checklist items, not requests to
submit files, change the protocol, or run privileged network commands now.

Source: `CSE361 Project Description.pdf`, supplied at
`D:\College\semester 5\Computer Networking\project\CSE361 Project Description.pdf`.
Page numbers below are one-based PDF pages:

- Page 1, section 2: general transport, portability, logging, reproducibility,
  packet-capture, and repetition requirements.
- Pages 6-7, Project 3, sections 1-5: CDDAP behavior, operational constraints,
  required scenarios, metrics, and deliverables.
- Page 8: Linux/Windows test tools and documenting impairment setup/cleanup.
- Page 9: Phase 2 test evidence and the updated Mini-RFC.
- Pages 10-11: specification/experimental-plan content and reproducibility.

## Additions and differences from our original plan

| Requirement | What to verify |
|---|---|
| UDP and custom binary framing | Sync, action, and confirmation traffic use UDP. Decode the finalized timestamp, sequence, and action fields from real packets. Page 6 gives 64-bit microseconds as an example, not the only permitted representation. |
| Continuous timing measurements | Periodic exchanges calculate both RTT and clock offset. Capture their evolution, rather than checking only initial synchronization. |
| Jitter handling | The high-jitter acceptance row explicitly calls for a rolling average of clock offsets. Check the algorithm and the measurements. |
| Deadline misses | Every received, expired action is dropped and explicitly logged as a deadline miss. The team's RFC additionally says no confirmation is sent. |
| Command count | Required experiment scripts simulate **50 coordinated commands under the specified profiles**. This is separate from the user's 50-client target; use 50 clients for these experiments, plus a four-client minimum-topology check. |
| Repetition | Repeat each measurement at least five times and report minimum, median, and maximum, explaining variance. Fifty commands within one run do not replace five independent measurement runs. |
| Packet evidence | Log every sent/received packet with timestamps and metadata. Retain pcap traces for at least two runs per test scenario. A practical choice is to capture every run. |
| Reproducibility | Record seeds, exact impairment configuration and direction, environment, raw CSVs, and commands/scripts to reproduce results and plots. |
| Portability | Exercise the real server/client on Windows and Linux. Linux is the preferred grading testbed. |

The 300-1000 ms lead range, payload limit of at most 256 bytes, general target
tolerance of ±15 ms, and minimum four clients agree with the team's RFC.

## Required scenario matrix

For each profile, wait for all expected clients to synchronize, issue exactly
50 uniquely identified commands with a documented cadence and valid lead time
(use 500 ms initially), and wait for the configured confirmation timeout after
the last command. Repeat at least five times from a clean application state.
Keep the seed fixed when reproducing a specific randomized run and record any
other seeds used. Record the rolling-average warm-up policy and avoid silently
excluding bad executions from the results.

For the baseline, symmetric-delay and high-jitter profiles, require all 50
expected clients to execute and confirm each command, as well as meeting the
profile's timing limits. Missing executions or confirmations prevent an overall
pass; a timing statistic over only the successful subset is insufficient.

With 50 clients, this creates **2,500 expected client/command pairs per run**,
or **12,500 per profile over five runs**. Under loss, keep those expected rows
and label missing outcomes; do not compute success rates only over arrivals.

| Profile | PDF setting (p. 7) | Acceptance / interpretation |
|---|---|---|
| Baseline LAN | No impairment | The PDF says executions must be within ±5 ms of each other. Record pairwise divergence. Pending instructor clarification, use the conservative gate `max(actual) - min(actual) <= 5 ms`, plus the general per-client target bound of ±15 ms. |
| Symmetric delay | `delay 50ms` | Apply 50 ms one-way delay in each direction. RTT should reflect the added round trip; offset adjustment preserves execution within ±15 ms of the target. |
| High jitter | `delay 40ms 20ms` | Verify rolling-average offset estimation and execution within ±25 ms of target under this profile. Also report the general ±15 ms result separately so the scenario-specific allowance remains visible. |
| Bursty loss | `loss 5% burst 10%` | Identify and log expired arrivals; do not execute them. Also retain explicit lost-command/unconfirmed outcomes. Loss alone does not make a received packet late; pair this profile with the controlled late-arrival checks TC19-TC21. |

The PDF's burst-loss text is a profile description, **not a verified executable
`tc` command**. Before running it, select and document a valid correlated-loss
or burst model with the instructor/team, including what the 10% parameter
means. Do not silently replace it with independent 5% loss or label a different
model as an exact match. Record this scenario as Blocked until that is settled.

For actual Linux experiments, retain the full accepted `tc` setup and removal
commands, `tc` version, interface names, seed, directions, and resulting qdisc
configuration. Use an isolated lab interface/network. Account for egress-only
impairment: a rule on server egress does not automatically impair client egress.
On loopback, establish the real traversal and capture placement before claiming
a symmetric profile; two physical/virtual endpoints are easier to interpret.
This document does not apply or remove qdisc settings.

Page 6 also calls for testing asymmetric delay. Retain TC35 as a required
**measurement** of bias/drift under asymmetry, even though the PDF gives no
numeric acceptance threshold for it. The team's symmetric-delay assumption
must be reported as a limitation, not used to omit that experiment.

## Required metrics and clock interpretation

| Metric | Collection and calculation |
|---|---|
| `execution_divergence_ms` | Per command, latest minus earliest actual execution in a common server-time frame. Include expected/executed counts; flag incomplete groups. |
| `calculated_clock_offset` | Per-client time series of estimated offset in milliseconds, tagged with sync sequence and sample time. Preserve raw and rolling-average estimates. |
| `deadline_miss_count` | Count packets actually received after their target and dropped for that reason. Do not include lost packets or missing confirmations in this count. |
| `rtt_variance` | Per-client variance of RTT samples during synchronization. Record window length, sample count, and units (ms squared if RTT is in ms). Record whether sample or population variance is used. |
| Execution error and variance | Signed actual-minus-target error, per-command execution variance, and error distribution over time. Keep these alongside the explicitly named metrics. |
| Late-packet drop rate | Expired received commands divided by received action-command packets; retain numerator and denominator. Also report expected delivery and execution rates separately. |
| Synchronization drift | Plot estimated offset and execution error over elapsed time. A changing estimate alone does not prove real clock drift; distinguish actual known clock drift from network-induced estimation error. |

The PDF describes confirmation timestamps as local execution times; the team
RFC describes them as server-time execution times. Settle the wire meaning in
the final RFC. Log raw local action start, the exact offset used at execution,
and the normalized server-time action start. With `offset = server - client`,
`actual_server = actual_local + offset`. Never compare unadjusted timestamps
from different clocks. Receiver arrival timestamps cannot replace action times.

Use [measurements_template.csv](measurements_template.csv) for one row per
expected client/command pair and [sync_template.csv](sync_template.csv) for one
row per timing exchange. These are empty schema templates, not fake results.
Packet logs are separate because they must cover all sends and receives.
The updated implementation uses integer milliseconds in all header timestamp
fields. The templates now use `_ms` timestamp columns to match it; compute
execution error directly as actual_server_ms minus target_server_ms. Keep
`rtt_variance` units as ms squared, not ms. If the wire unit changes, update
the schema and calculation labels together.

For drops/missing results, keep the identifying fields and outcome, leaving
unobserved timestamps blank. Derive scenario summaries from raw rows; do not
turn missing executions into zero error. A clock-offset estimate must be
validated against controlled clock shifts and independent action evidence
(TC08), since self-reported times can mask a clock-conversion bug.

## Additional checks

These PD cases extend the original suite. All begin as Not run. Use the common
procedure above and retain 50 clients except where a row calls for both four
and fifty. Ambiguous criteria stay documented or Blocked until resolved.

| ID | Basis | Setup / input and steps | Expected result / evidence |
|---|---|---|---|
| PD01 | PDF p. 6 | Capture a full real sync/action/confirmation exchange from the finalized server and client; decode the binary header against the final RFC. | All custom protocol traffic is UDP; exact field lengths/order/units encode precise timestamps, sequence and action; decoded values match application logs. |
| PD02 | PDF p. 6 | Collect at least three sync intervals on all 50 clients; compare t1/t2/t3/t4 samples with recorded RTT and offset calculations. | RTT and offset are updated periodically using consistent clocks/units; measurements match the documented algorithm and capture timestamps within documented instrumentation limits. |
| PD03 | PDF p. 7 | Run 50 commands without impairment, on both the four-client minimum topology and the requested 50-client topology; repeat five times. | Complete client groups satisfy the conservative baseline divergence gate of 5 ms and general target error of ±15 ms; retain per-command results and flag the PDF wording interpretation. |
| PD04 | PDF p. 7 | Run 50 commands with symmetric 50 ms one-way delay after sync warm-up; repeat five times. | RTT reflects added round-trip delay; every delivered, validly scheduled action meets ±15 ms target error; all expected outcomes and losses are accounted for. |
| PD05 | PDF p. 7 | Run 50 commands with the 40 ms / 20 ms jitter profile; inspect offset samples and rolling-average calculations; repeat five times. | Rolling-average offset estimation is implemented as documented; execution meets the profile-specific ±25 ms target criterion; report ±15 ms results separately. |
| PD06 | PDF pp. 6-7 | Resolve the burst-loss model, run 50 commands per run under it five times, and add controlled expired arrivals using TC19-TC21. | No expired arrival executes; each is logged with a deadline-miss reason; counts/rates match received expired packets, while lost packets remain separate. Block profile fidelity until the model is agreed. |
| PD07 | PDF p. 6 | Repeat TC35 across 50 commands per run, logging directional delay, offset time series, execution error, and drift; run five times. | Reproducible asymmetric-delay measurements and explained bias/limitations; no invented timing pass threshold. |
| PD08 | PDF pp. 6-7 | Trace a command's receive, buffer insertion, actual action start, and confirmation on all 50; compare raw local timestamps and offset-normalized values. | Future absolute server deadlines are buffered and executed locally; confirmation time meaning is documented and consistent with actual action start, not packet arrival. |
| PD09 | PDF p. 7 | Count command IDs and expected recipient rows for every required profile run. | Exactly 50 commands and 2500 expected pairs per 50-client run; launcher process count is not used as command-count evidence. |
| PD10 | PDF p. 1 | Audit measurements for each profile and minimum-topology baseline; reproduce a selected randomized run with its recorded seed. | At least five independent measurement runs; minimum/median/maximum and variance explanation; recorded seeds/configuration permit reproduction without promising identical OS scheduling. |
| PD11 | PDF p. 1 | Compare packet logs on both sides with captures for sync, commands, confirmations, and injected malformed/expired traffic. | Every send/receive has a timestamp, endpoint, direction, type/length where decodable, and sequence where available; drops and parse errors are explicit. |
| PD12 | PDF pp. 1, 7 | Inspect each required scenario's evidence directory and open captures from at least two runs. | Readable pcaps show synchronization exchanges and action/confirmation traffic; capture loss, clock source and capture placement are documented; paths map to run IDs. |
| PD13 | PDF p. 7 | Recalculate required metrics from raw measurement and sync CSVs for a complete run and a run with missing results. | Divergence, clock-offset series, deadline misses and RTT variance agree with logs; denominators/units/windows are explicit; incomplete groups and missing samples remain visible. |
| PD14 | PDF pp. 1, 8 | Run finalized server/client on Windows and Linux; execute baseline on four and fifty clients, retaining versions, commands, and results. | Real application works on both platforms with minimal documented configuration changes; Linux impairment tests use the recorded Linux setup. |
| PD15 | PDF pp. 7-11 | From a clean checkout, follow the documented experiment procedure and scripts through setup, 50-command runs, evidence collection, cleanup, and regenerating plots from raw CSVs. | Scripts reproduce the experiments and plots; exact network commands and environment are retained; Phase 2 evidence and final RFC explain wire format, timing/averaging, buffering, errors and limitations. Mark missing automation as Blocked. |

## Evidence bundle and completion checklist

For each scenario/run retain a timestamp and seed labeled directory containing:

- A manifest with commit, scenario, repetition, client/command counts, seed,
  OS/Python/tool versions, topology, timing units and confirmation timeout.
- Exact application commands, accepted impairment setup/removal commands,
  direction/interface mapping, and observed qdisc state.
- Server/client packet and action logs; raw measurement and sync CSVs.
- Pcap files (at least two runs per scenario) and capture-loss statistics.
- Per-command metrics and run summaries, plus a script that regenerates the
  report's graphs, including execution divergence versus network jitter.

Phase 2 also asks for an updated Mini-RFC with procedures, reliability, and the
experimental plan (sections 4-7). Check that those match the implemented and
tested behavior. The document's general design constraints additionally ask
for a protocol name/version, two original mechanisms or field definitions,
their justification, and standard socket/serialization libraries rather than
external networking/game libraries. Review those against the final code/RFC;
this test plan does not assert their originality or invent mechanisms for them.

The existing launcher provides process startup and log collection only. The
50-command driver, protocol assertions, impairment automation, packet capture,
metric aggregation, and plot regeneration still need to be connected to the
finished application. Empty CSV schemas and this checklist are preparation,
not evidence that those deliverables are complete.
