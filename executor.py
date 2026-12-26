import shared
import struct
import time

CONFIRM_MSGTYPE = 4

def now_ms():
    return time.time_ns() // 1000000

def executeEvent(event,exec_time,seq):
    local_exec_time = exec_time - shared.offset
    delay = local_exec_time - now_ms()
    if delay > 0:
        time.sleep(delay / 1000)
        print(f"executing event {event} seq={seq} at local time {now_ms()}\n", end="", flush=True)
        executed_at = now_ms() + shared.offset
        confirm = struct.pack(shared.header, 1, CONFIRM_MSGTYPE, event, seq, executed_at, 0, 0)
        shared.clientSocket.sendto(confirm, shared.addr)
    else:
        print(f"event dropped, received after planned time. seq={seq} late_by_ms={-delay}\n", end="", flush=True)
