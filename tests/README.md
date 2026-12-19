# 50-client acceptance tests

Target: `server2.py` and `main_client.py`, including `sending.py`,
`executor_receive.py`, `executor.py`, and `shared.py`. The older `server.py` and `client.py`
are excluded. These tests are prepared for the completed application; they do
not imply the current implementation works.

## Requirements and decisions

The supplied `CSE361 Project Description.pdf` adds course requirements beyond
the team's RFC. See [Project 3 requirements and additional tests](project3_requirements.md)
for source page references, the required network profiles, metrics, repetitions,
and 15 additional checks (PD01-PD15). Keep TC01-TC50 as the original 50-client
suite. The PDF requires **50 coordinated commands**, not 50 clients; our plan
uses 50 clients as requested and also covers that separate command count.

`Network_RFC.pdf`, sections 1.2 and 2.1, specifies:

- Execution within **±15 ms of the target server timestamp** for each client.
- Command lead times of **300–1000 ms**, inclusive.
- Maximum application payload of **256 bytes**.
- At least four clients for a coordinated action; this acceptance run uses **50**.
- Periodic clock synchronization, confirmations carrying execution time in the
  server clock, and dropping expired commands without confirming them.
- Symmetric network delay is an assumption. Asymmetric-delay tests characterize
  behavior outside that assumption; they do not inherit the ±15 ms guarantee.

The updated server and client now agree on `!BHBIQQQ`: a 32-byte network-order
header with version (8 bits), message type (16), command type (8), sequence (32),
and three 64-bit timestamps. Current timestamp values are **integer milliseconds**.
The server appends the six-byte payload `server` to its action commands, giving
38-byte datagrams. The client must parse the first 32 bytes separately from
any payload. The sender currently requests sync with version 1 while the server
replies and sends commands with version 2; neither side validates the version.
Align the final RFC and version policy before version-validation tests. Payload
encoding and the meaning of command type 3 also need documentation. Do not use
the excluded implementations as a reference.

Tests labeled **Proposed** below need a team decision: the RFC does not define
retry/deduplication policy, validation/error behavior, membership expiration,
recovery timeouts, sequence wraparound, or resource budgets. Record the agreed
behavior before treating these as release gates. Tests labeled **RFC** use the
requirements above; **Integration** checks that components work together;
**Characterization** records behavior without an assumed pass threshold.

## Readiness checklist

Reviewed commit: `eac4005bd6b5f5aed62828fa710b47a0f89730dc` on 2026-12-10.
See [the implementation review and smoke result](implementation_review.md).
Shared state, queue consumption, worker startup, server command packing and
confirmation storage have been implemented. The previous circular imports are
resolved. Keep those checks, but remove them from the outstanding-fix list.

Current blockers before expecting acceptance passes:

- `main_client.py` unpacks the entire datagram as a header. The server's own
  payload-bearing command raises `struct.error` before it reaches the executor.
- Correct the clock-offset formula to `((t2-t1) + (t3-t4)) / 2` with a documented
  integer rounding policy. The current second subtraction adds symmetric network
  delay to the estimate. Add RTT calculation and rolling offset averaging.
- `sending.py` never advances its counter: every sync request uses sequence 1.
  Match responses to outstanding requests before updating the offset.
- Dispatch only valid response/action message types, and do not treat an action
  received before synchronization as a timing response.
- `executeEvent` prints an event but never sends ACTION_CONFIRM. Pass the command
  sequence and relevant timestamps through the executor to support attribution.
- Record structured late-drop reasons, actual action start, and the offset used
  for that action. The current event print omits sequence, target and offset.
- Enforce/document header version and payload rules; validate datagrams without
  losing the server receive thread or the client's main receive loop.
- Add observable client identity/address, sequence, target time, actual action
  start time, confirmation receipt, worker errors, and server missing-client
  results. Choose a bounded confirmation timeout and record it in each run.

This review changed test material and launcher diagnostics, not application code.

## Run with 50 real clients

Use Python 3; the launcher has no third-party dependencies. From the repository
root, start the application server in terminal A:

```powershell
python -u server2.py
```

In terminal B:

```powershell
python tests/launch_clients.py --clients 50 --duration 120
```

Use the server's command interface in terminal A while the launcher is running:
enter `2`, then `500` to schedule its current event type 3 with a 500 ms lead;
enter `1` to print the confirmation dictionary. The server has no command-type
or payload input yet; custom payload/deadline cases need a controlled protocol
driver or a future server submission interface. Verify 50 distinct client socket
addresses have synchronized using packet evidence or instrumentation. A live
process and a populated server client list do not establish correct clock sync.

For staggered registration or a longer session:

```powershell
python tests/launch_clients.py --clients 50 --stagger-ms 100 --duration 300
python tests/launch_clients.py --clients 50 --duration 1800
```

Each invocation creates a new `tests/results/<UTC timestamp>/` directory with
`C01.log` through `C50.log` and `summary.json`. Labels identify launcher
processes; map their socket addresses in application logs. The launcher also
sets `CDDAP_TEST_CLIENT_ID`, which the application may use for instrumentation.
The application currently does not read that variable.

The launcher starts real `main_client.py` processes, observes them, and stops
only the processes it started when the duration ends or Ctrl+C is pressed.
It leaves the separately started server running. Exit code 1 indicates a
launch failure, a client process exiting during observation, or a Python traceback
in any client log; 130 indicates
an interrupted run without such failures. Exit code 0 means only that all
processes stayed alive without a logged Python traceback. **It is not an
application test pass.** Worker threads and the main receiver can fail while a
process remains alive; inspect logs, verify receive/sync progress after each
command, and execute the cases. The launcher records `traceback_detected` per
client and a total in its summary; this does not detect every possible deadlock
or silent failure.
No protocol assertions, packet injection, or network impairment are automated.

The current client destination is hardcoded to `127.0.0.1:5677`. For distributed
tests, the team must first make the destination configurable. Fifty processes
on one machine exercise concurrency but cannot establish performance on fifty
separate devices. Avoid running other servers on the same port.

## Common procedure and evidence

Unless a row says otherwise, start a fresh server and 50 clients (C01–C50),
wait for all to synchronize, use a harmless observable action and a 500 ms lead
time, and wait through the agreed confirmation timeout. Do not reuse a run
after malformed-packet tests if a worker has failed.

For every case record the commit, OS/hardware, topology, case ID, lead time,
payload byte length, impairment settings/seed, timeout, expected client set,
actual result, and log paths. Mark **Not run**, **Blocked**, **Pass**, or **Fail**;
start all cases as **Not run**. A blocked case needs its missing implementation
or unresolved policy recorded, rather than a guessed pass.

Copy [results_template.csv](results_template.csv) for each acceptance run. It
contains all 50 cases and blank actual-result/evidence fields; open it in a
spreadsheet or edit it as CSV. Keep completed copies with that run's logs.
It also includes PD01-PD15 from the course description, for 65 checks total.

For every command, capture one row per client: client/address, sequence,
target server timestamp, actual action start in server time, execution count,
and confirmation receipt. For the current millisecond timestamps, compute
`error_ms = actual_server_ms - target_server_ms` directly. The normal no-loss acceptance target
is 50/50 executions and 50/50 uniquely attributed confirmations, each with
`abs(error_ms) <= 15`. Also report min/max error, p95 absolute error, and
`max(actual) - min(actual)` across clients. The RFC's per-client ±15 ms bound
allows up to 30 ms between the earliest and latest client.
That alone does not satisfy the course's stricter baseline scenario. Apply the
profile-specific baseline and jitter criteria in the Project 3 supplement and
report them separately from the general RFC limit.

Verify the action actually starts; a valid-looking confirmation alone cannot
prove it did. Do not use confirmation arrival time as execution time. Where
possible, independently timestamp an instrumented harmless action on the
shared host or with a synchronized external observer on distributed hosts.

## Test cases

Every case below uses 50 clients unless it explicitly changes the connected
subset. Fault-injection cases require a controlled UDP proxy or equivalent
lab tooling; preserve distinct endpoints and the finalized wire format.

| ID | Basis | Setup / input and steps | Expected result / evidence |
|---|---|---|---|
| TC01 | Integration | Start server, then launch all 50 clients in a burst. | 50 distinct endpoints register and synchronize; no process or worker exceptions. |
| TC02 | Integration | Launch 50 clients with 100 ms between starts. | All 50 synchronize; earlier entries remain registered without duplicates. |
| TC03 | RFC | After all 50 sync, enter server menu 2 then 500; the real sender emits type 3, event 3, and payload server. Check parsing, action and confirmations. | All 50 accept the 32-byte header plus six-byte payload without receiver exceptions, execute within ±15 ms, and return correctly attributed confirmations; apply PD03 baseline divergence too. |
| TC04 | RFC | Repeat TC03 with the minimum 300 ms lead. | Same 50/50 execution and timing criteria. |
| TC05 | RFC | Repeat TC03 with the maximum 1000 ms lead. | Same 50/50 execution and timing criteria. |
| TC06 | RFC | Capture at least three sync rounds at the current 250 ms interval on all 50 clients, then send an action. | Requests have distinct correlatable sequences, offsets refresh, receivers remain active, and normal action criteria hold. Sequence matching is an integration safeguard beyond the RFC's periodic-sync requirement. |
| TC07 | Integration | Capture sync exchanges from all 50 endpoints and decode the current !BHBIQQQ header and millisecond fields. | Every response returns to its requester, echoes the matching sequence and t1, and carries valid t2/t3; protocol version follows the documented policy. |
| TC08 | RFC | First use controlled t1/t2/t3/t4 values 1000/1050/1050/1100 ms: true offset 0, RTT 100 ms. Then virtualize clocks with C01-C25 2 s ahead and C26-C50 2 s behind. | Symmetric delay yields zero offset, not 50 ms; shifted clocks yield the correct signs and magnitudes; actions meet ±15 ms in normalized server time. |
| TC09 | Integration | Hold a sync response, let a newer request complete, then deliver the stale response. | Stale response cannot overwrite the latest matched offset; subsequent actions remain correct. |
| TC10 | Integration | In a clean session deliver an action before the first sync response; separately deliver a response with a nonmatching sequence while sync is outstanding. | Neither packet establishes or overwrites the offset as a matching sync response. Normal matching sync can complete and subsequent actions work. |
| TC11 | RFC | With an agreed valid command/payload encoding, use a controlled sender to deliver a 32-byte header plus 256-byte ASCII payload to all 50. | Entire payload is preserved for its documented action handling; header parsing tolerates payload bytes and normal timing/confirmations hold. Current menu cannot submit this payload. |
| TC12 | RFC | Under the agreed text-payload encoding, deliver a 32-byte header plus exactly 256 encoded bytes of multibyte UTF-8 to all 50. | Limit is measured in bytes; payload is intact and treated according to documented command semantics. Block text-specific assertions until encoding/semantics are agreed. |
| TC13 | Proposed | Submit a payload of 257 encoded bytes through the server interface. | Reject it according to the agreed policy; no partial broadcast, crash, or truncated action. |
| TC14 | Proposed | Submit an empty payload with a defined command type. | Document and enforce the agreed allow/reject policy consistently across all 50. |
| TC15 | Proposed | Document supported event types, then submit a different command type using a controlled sender; current menu always sends event 3. | Agreed handling of unsupported types is consistent; no unrelated action or receiver crash. Do not invent a supported event list from the current generic print. |
| TC16 | Integration | Send two commands with distinct sequences and deadlines 500 ms apart. | Both execute and confirm with their own sequence and target on all 50. |
| TC17 | RFC | Send A with 1000 ms lead, immediately followed by B with 300 ms lead. | B executes before A on each client, at the respective deadlines, despite arrival order. |
| TC18 | Integration | Send two distinct sequences with the same target time. | Both actions execute on every client; neither is overwritten or lost; record per-action timing. |
| TC19 | RFC + PDF | Deliver an action already 100 ms past its target to all 50, retaining receive, dispatch and execution-time evidence. | No execution or confirmation; each expired arrival is explicitly logged with client, sequence, target and late-drop reason. Distinguish arrival-after-deadline from a scheduler that missed a timely arrival. |
| TC20 | RFC | Delay action delivery to C01–C10 until 100 ms after target; deliver normally to C11–C50. | Exactly 40 execute/confirm; 10 drop; server identifies those ten as missing after timeout. |
| TC21 | Characterization | Sweep arrival from 20 ms before to 20 ms after target in 5 ms steps; capture receive time, queue/dispatch time, offset snapshot and action start. | Expired arrivals are dropped; separate network deadline misses from executor scheduling misses, and record near-boundary timing without assuming the 300 ms lead guarantee. |
| TC22 | Proposed | Deliver the same command packet twice before its deadline to all 50. | Verify the agreed duplicate policy; recommended at-most-once action and one unique server result per client/sequence. |
| TC23 | Proposed | Replay a completed sequence with a fresh future target. | Verify agreed replay/sequence-reuse policy; no silently corrupted completed results. |
| TC24 | Integration | Reorder distinct command datagrams, keeping delivery comfortably ahead of each target. | Every action follows its target time and sequence; no dependency on arrival order. |
| TC25 | RFC | Drop the command only for C01–C05. | Those five do not execute/confirm; other 45 meet timing; server names exactly the missing five after timeout. |
| TC26 | RFC | Allow all executions, but drop confirmations from C01–C05. | Independent action evidence shows 50 executions; server marks five unconfirmed and does not claim they definitely never executed. |
| TC27 | Proposed | Duplicate each client's confirmation datagram. | Server shows 50 unique results for the sequence, not 100 clients or executions. |
| TC28 | Integration | Reorder confirmations from two command sequences. | Server attributes each result by both endpoint and sequence, regardless of arrival order. |
| TC29 | Proposed | Send confirmations for an unknown sequence and from an unregistered endpoint. | No pollution of valid command results; handle according to the agreed validation policy. |
| TC30 | Proposed | Drop the first synchronization request from ten clients. | They recover within the agreed retry timeout; other 40 remain usable; capture recovery time. |
| TC31 | Proposed | Drop the first synchronization response to ten clients. | Retry/resync recovers those ten within the agreed timeout without blocking the server. |
| TC32 | Proposed | Drop periodic sync responses for one interval, then restore delivery. | No worker hangs; documented holdover/resync policy applies; measure action timing and recovery. |
| TC33 | Characterization | Add symmetric 10 ms one-way delay with 500 ms lead. | Record 50-client completion and error distribution; compare against RFC timing target. |
| TC34 | Characterization | Add symmetric one-way delays varying from 0–50 ms using a fixed seed. | Record losses, deadline misses, and offset error; preserve impairment settings for repeatability. |
| TC35 | Characterization | Add 10 ms upstream and 80 ms downstream delay. | Report offset bias and timing; label as outside the RFC's symmetric-delay assumption. |
| TC36 | Proposed | Inject empty, 1-byte, 31-byte and oversized header-only sync datagrams into the server; follow each with valid sync and an action. | Receive thread still answers sync and broadcasts correctly to all 50; malformed packets do not register phantom clients. Server menu responsiveness alone is insufficient. |
| TC37 | Proposed | Inject empty, 1-byte, 31-byte and invalid-length response packets into each client; follow each with valid sync and an ordinary payload-bearing action. | Every receiver continues processing sync and actions without traceback; live processes alone cannot establish receiver health. |
| TC38 | Proposed | Inject an unsupported version in otherwise valid packets, then valid traffic, at both sides. | Agreed rejection policy; no invalid execution or receiver failure; valid traffic still works. |
| TC39 | Proposed | Inject an unknown message type both before and after initial synchronization at both sides; then send valid traffic. | Agreed rejection policy; offset is not derived from unknown packets, unrelated event types are not dispatched, and receivers remain functional. |
| TC40 | Proposed | Inject invalid payload encoding and an over-limit command datagram into each client. | Safe rejection under the agreed encoding/length policy; subsequent valid actions work. |
| TC41 | Proposed | Inject a future command from a different UDP source endpoint to the clients. | Enforce the agreed trusted-server/source policy; record that source filtering alone is not authentication. |
| TC42 | Integration | Stop C01–C10 after registration, then broadcast to the registered group. | Remaining 40 meet timing; ten missing results are reported within the configured timeout; server stays responsive. |
| TC43 | Proposed | Restart the stopped ten as new processes, wait for sync, and broadcast. | Exactly 50 live recipients under the agreed membership policy; no stale endpoint counted as a new live client. |
| TC44 | Proposed | Start all 50 while server is offline; start server 10 s later. | Clients recover within the agreed startup retry timeout, then normal action succeeds. |
| TC45 | Proposed | Restart server while all 50 clients remain running. | Documented reconnect/resync and sequence-reset policy restores service within the agreed timeout; no stale action replay. |
| TC46 | Integration | Start 25 clients, synchronize, add the other 25, wait for sync, then send an action. | All 50 execute; joining does not disrupt existing clients. |
| TC47 | RFC | Temporarily leave only four clients connected, send an action, then restore all 50 and repeat. | Both groups meet timing; four-client RFC minimum and 50-client target both work. |
| TC48 | Characterization | Use a controlled sender for a 100-command burst to all 50, each with 1000 ms lead and a unique sequence; observe the current thread-per-event executor. | Record 5000 expected pairs, peak thread count, queue loss, timing and completion; agree on overload limits before gating. Do not assume menu input can generate a repeatable burst. |
| TC49 | Characterization | Run 50 clients for 30 min, issuing one command every 5 s with periodic sync enabled. | Record 360 commands / 18,000 expected pairs, error percentiles, missing/duplicate results, CPU, thread count and memory growth; agree resource budgets. |
| TC50 | Integration | After a healthy 50-client action, stop the launcher, stop server, then restart both and repeat TC03. | Owned client processes exit, port can be rebound, clean run has no stale state, and all 50 pass the new action. |

For TC49, issue exactly 360 commands; do not rely on ambiguous inclusion of
both the start and end of the 30-minute interval. For TC48/49, use a lightweight
action so action duration does not dominate the scheduling measurement.

## Completing automation later

The launcher deliberately starts real application processes without importing
their modules into the test process; importing shared.py creates a socket and
importing main_client.py starts its workers and receive loop.
Once the team stabilizes the implementation, expose a command submission API
or a noninteractive server mode and structured action/result logs. Use those
to turn the normal-path rows into assertions over all 50 real clients. Add a
protocol-aware fault proxy only after the wire layout and the proposed policies
are settled. Keep the end-to-end run on the real server and client entry points.
