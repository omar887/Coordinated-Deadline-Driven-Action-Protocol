# Review of the updated phase 2 implementation

Reviewed on 2026-12-10 at commit
`eac4005bd6b5f5aed62828fa710b47a0f89730dc`. Application files were left unchanged.
Scope: `server2.py`, `main_client.py`, `shared.py`, `sending.py`,
`executor_receive.py`, and `executor.py`. The obsolete server/client pair was
excluded. This is a focused review and smoke run, not completion of the
65-check acceptance suite or the five-run measurement experiments.

## What improved

- Shared state is now in `shared.py`; the earlier circular imports are gone.
- Both sides use the same 32-byte, network-order `!BHBIQQQ` header.
- Timestamps are now integer milliseconds on both sides.
- Server replies include the correct destination; commands pack successfully
  with an incrementing command sequence and a millisecond deadline.
- The executor consumes a thread-safe queue and starts event worker threads.
- Server confirmation storage is now a dictionary indexed by sequence/address.

## Findings and test coverage

| Priority | Finding | Evidence / impact | Tests to rerun |
|---|---|---|---|
| Blocking | Ordinary commands crash the main receive loop. | `main_client.py:19` unpacks the entire message as 32 bytes, but `server2.py:37` sends 32 header bytes plus the six-byte payload `server`. All 50 real clients raised `struct.error` on the server's own command. | TC03 first, then TC04-TC05 and TC11-TC12. |
| High | Offset arithmetic adds network delay to the offset. | `main_client.py:25` subtracts `(t3-t4)` instead of adding it. With t1/t2/t3/t4 = 1000/1050/1050/1100 ms, true offset is zero; the current expression returns 50 ms. This source-isolated calculation was evaluated without modifying the application. | TC08, TC33, PD02, PD04. |
| High | No action confirmations are emitted. | `executor.py:7` sleeps and prints, but never sends a datagram. `executor_receive.py:13` passes only event and deadline, omitting sequence. Server storage exists but cannot receive genuine executor confirmations from this implementation. | TC03, TC16, TC26, TC28, PD08. |
| High | Sync replies are not correlated to outstanding requests. | Repeated calls to the actual `create_message` function produce sequences 1, 1, 1 because `sending.py:10` never advances `counter`. `main_client.py` checks neither sequence nor echoed t1 before changing offset. | TC06-TC10. |
| High | Dispatch can accept the wrong packet as synchronization. | At `main_client.py:22`, any message while offset is None follows the offset-update branch. After sync, any non-response message is queued as an action. | TC10, TC39, PD08. |
| High | Malformed datagrams can stop a receiver while the process stays alive. | Exact-length unpacking has no length/type/version handling. The client catches only socket timeout; the server receive thread has no exception handling. Other non-daemon threads keep the process running after an uncaught receiver exception. | TC36-TC40; verify receiver progress, not only process liveness. |
| Required feature gap | RTT, rolling-average offsets and structured packet/action measurements are absent. | The current client stores only the latest offset, and executor prints do not contain sequence, target, receive time, or offset used. No RTT calculation or rolling history is present in the reviewed files. | PD02, PD05, PD11-PD13. |
| Policy / feature gap | Versions, action payload semantics and missing-client results need completion. | Sync requests use version 1; server responses/actions use 2 without validation. The menu fixes event 3 and payload `server`; executor ignores payload. The server retains confirmations but has no confirmation timeout, expected-client snapshot or missing-client report. | TC07, TC11-TC15, TC25-TC29, TC38, TC42. |

These findings change test setup and regression emphasis. They do **not** lower
the RFC/course timing limits or remove unimplemented mandatory behavior from
the expected results. Duplicate/retry/security policies remain Proposed until
agreed; they should not be described as course-mandated features.

## Real 50-client smoke result

Started the actual server with piped menu input, then 50 actual `main_client.py`
processes on loopback. After two seconds, submitted menu `2` and lead `500`;
after 1.5 seconds, submitted menu `1`. Each process had a separate stdout/stderr
log. A startup timeout and cleanup terminated only processes created by the
smoke harness. No impairment rules were applied.

| Observation | Result |
|---|---|
| Client processes alive before command | 50/50 |
| Client logs with `unpack requires a buffer of 32 bytes` | 50/50 |
| Client logs with an execution message | 0/50 |
| Client processes still alive after receiver failure | 50/50 |
| Server confirmation dictionary after the command | Empty (`{}`) |
| Smoke verdict | **Fail**: the normal payload-bearing command cannot reach execution. |

Raw local evidence: `tests/results/review_20261210T144534_448242Z/`, containing
`server.log`, `C01.log`-`C50.log`, and `summary.json`. Results directories are
gitignored; archive the logs separately if sharing this review. This run
established the normal-path parsing failure; it did not measure correct clock
synchronization, timing tolerances or packet loss. There is no pcap for this
diagnostic run, so it is not a course measurement-evidence bundle.

The launcher has been updated to flag logged Python tracebacks even if all
processes remain alive. Its `protocol_verdict` remains `NOT_EVALUATED`; absence
of a traceback is still insufficient to establish correct protocol behavior.
This diagnostic was verified in a second real-server run: 50/50 clients stayed
alive before cleanup, 50/50 logs were flagged, and the launcher returned exit 1.
Evidence: `tests/results/launcher_check_20261210T144836_364397Z/`.

## Recheck order

1. Reproduce TC03 with the real six-byte payload. Restore a working receive
   path before running payload boundaries, ordering, timing or load experiments.
2. Verify TC06-TC10 with known timing samples and distinct sync sequences,
   including the zero-offset symmetric-delay example above.
3. Require actual execution and matching confirmations in TC03/TC16; inspect
   sequence preservation and local/server timestamp conversion.
4. Run TC19-TC21 and TC36-TC40 with packet injection, checking that receivers
   continue processing valid traffic afterward.
5. Run the full 50-client and PDF profile suites with the required measurements,
   independent runs, packet captures and evidence. Keep current unrun cases
   unrun until their actual procedures have been executed.
