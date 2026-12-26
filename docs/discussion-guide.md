# Discussion guide for the revised CDDAP implementation

Start with [the four-page RFC](Mini_RFC.pdf), then open the [real baseline capture](../tests/results/2026-12-26_06-20-46/baseline/36101/traffic.pcap) and [experimental report](Experimental_Report.pdf). The older reconstructed practice file describes a superseded packet layout.

## Explain the design in thirty seconds

Imagine four cameras receiving the same trigger at different times. Each must take its picture at a common future time. Our server sends that time in advance. Each client estimates the difference between its clock and the server's, converts the deadline to local time, waits and reports when it fired. A late arrival is discarded. We simulate the camera trigger with an event log.

## Walk through the code

1. [shared.py](../shared.py) defines version 2, the 32-byte binary layout, a clock and the shared socket and queue. The clock starts near Unix time and advances using monotonic elapsed time. A later wall-clock correction cannot shift an already scheduled action.
2. [sending.py](../sending.py) sends a request every 250 ms. IDs increase. The last 16 outstanding (sequence, t1) pairs allow matching responses once.
3. [server2.py](../server2.py) registers the client's IP and port, records t2 and t3 and echoes t1. Option 2 accepts 300–1,000 ms and sends one common absolute deadline to each endpoint. This is repeated unicast over UDP.
4. [main_client.py](../main_client.py) records t4. For replies it subtracts server processing time from the round trip, calculates offset and averages up to eight estimates. For commands it checks the sender, type, event, offset and ID before queuing work.
5. [executor_receive.py](../executor_receive.py) starts one worker per queued command. Sync continues in parallel. The rolling deque holds eight samples. The separate thread-safe command queue holds pending actions.
6. [executor.py](../executor.py) subtracts the saved offset from the deadline. Negative delay means drop. A packet received in time but delayed in the queue has a separate reason. Zero delay executes immediately. Positive delay sleeps. The worker records one timestamp, sends that local value and its converted estimate, and leaves the third slot zero.
7. Server option 1 reports missing confirmations, worst absolute error, spread and population variance. A complete success requires at least four participants, all expected replies, and at most 15 ms normalized target error. A missing reply cannot by itself explain what happened.

## Do one calculation

With t1=1000, t2=1060, t3=1062 and t4=1102, RTT is (1102−1000)−(1062−1060)=100 ms. Offset is ((1060−1000)+(1062−1102))/2=+10 ms. A server deadline of 2000 maps to client time 1990. If the action starts at 1992, T1 in the confirmation is 1992 and T2 is 2002. The estimated error is +2 ms. No extra half-RTT subtraction is necessary.

## Decode Wireshark

Filter the linked capture with `udp.port == 57151`. Both IPs are 127.0.0.1. The server uses port 5677. The UDP length is 40 including its 8-byte header. The custom data is 32 bytes. The 256-byte limit is a maximum.

| Frame | Type | What to point out |
|---|---|---|
| 1 | 1 request | Client send t1, sequence 1 |
| 2 | 2 response | Same sequence and t1 plus server t2 and t3. Client records t4 after reception. |
| 1394 | 3 command | Event 3, command ID 1, deadline 1798258850545 |
| 1739 | 4 confirm | Local start 1798258850546 and identical normalized time because offset was 0 |

Read the payload as `!BHBIQQQ` in big-endian order. Version starts at byte 0, message type at 1, event at 3, sequence at 4, and T1/T2/T3 at 8/16/24. For commands use `udp.port == 5677 && udp.payload[1:2] == 00:03`. Change the last byte to 04 for confirmations. Match by client endpoint and command ID. Packet observation time is different from the values in the message.

## Defend the numbers

- **Baseline** passed five times. Worst spread was 4 ms against a 5 ms bound. Rounding and scheduling still cause small differences.
- **Symmetric delay** added about 100 ms round trip. Equal directional delays cancel. Worst absolute error was 4 ms.
- **Jitter** reached 12 ms worst target error and 18 ms maximum spread. Error measures distance to the target. Spread measures latest minus earliest. Two clients at −9 and +9 ms have 18 ms spread and each is within 15 ms.
- **Loss** saw 11,863 normal executions and 11,242 confirmations out of 12,500. With additional valid 300 ms deadlines over 400 ms delay, all 1,197 received probes were dropped. 53 probes had no recorded arrival. The handout's literal burst syntax failed, so the implemented model assumes 10% persistence and about 5% steady-state loss.
- **Asymmetry** gave −20 ms estimated offset because (20−60)/2=−20. Clients therefore fired about 21 ms late. The server adds the biased offset back and can report success even when actual timing is wrong. Independent single-host measurements revealed the failure. There is no separate asymmetric acceptance threshold in the four-row test matrix.

## Likely follow-up questions

**Why UDP?** Each command has its own deadline. Replaying an expired trigger is undesirable. UDP can lose, reorder or duplicate messages. Command IDs suppress duplicates and independent workers allow out-of-order future commands. The implementation has no reliable retransmission or authenticated session.

**Why freeze the offset?** Scheduling and reporting then use the same conversion even if a new sync reply arrives while waiting. The cost is that an improved estimate does not retime the existing command.

**What can still go wrong?** Python sleep may return late. The system assumes similar forward and return delays. Participants share one host in these tests, so physical clock drift remains untested. A missing confirmation is ambiguous. Endpoints do not expire automatically. Restart clients with a new server session.

**How do I demonstrate it?** Start the server and four clients, wait for sync, enter 2 then 500 at the server, wait one second and enter 1. Stop clients with Ctrl+C and the server with 0. A negative lead is now rejected. Show the [real delayed-probe evidence](../tests/results/2026-12-26_06-20-46/loss/36101/commands.csv) for commands 51–55 instead.
