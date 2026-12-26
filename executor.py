import shared
import struct
import time

CONFIRM_MSGTYPE = 4

def now_ms():
    return shared.now_ms()

def executeEvent(event,exec_time,seq,received):
    offset = shared.offset
    local_exec_time = exec_time - offset
    delay = local_exec_time - now_ms()
    if delay >= 0:
        time.sleep(delay / 1000)
        local_time = now_ms()
        executed_at = local_time + offset
        print(f"executed {seq} {received} {offset} {local_time} {executed_at}\n", end="", flush=True)
        confirm = struct.pack(shared.header, 2, CONFIRM_MSGTYPE, event, seq, local_time, executed_at, 0)
        shared.clientSocket.sendto(confirm, shared.addr)
        print(f"packet {now_ms()} TX {shared.addr[0]}:{shared.addr[1]} {len(confirm)} {confirm.hex()}\n", end="", flush=True)
    else:
        reason = "deadline_miss" if received > local_exec_time else "queue_late"
        print(f"dropped {seq} {received} {offset} {reason} {-delay}\n", end="", flush=True)
