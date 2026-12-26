import time
import shared


def executeEvent(event, exec_time, seq, received, offset):
    local_exec_time = exec_time - offset
    delay = local_exec_time - shared.now_ms()
    if delay >= 0:
        if delay > 0:
            time.sleep(delay / 1000)
        local_time = shared.now_ms()
        server_time = local_time + offset
        shared.log(f"executed {seq} {received} {offset} {local_time} {server_time}")
        shared.send(shared.clientSocket, shared.addr, shared.ACTION_CONFIRM,
                    event, seq, local_time, server_time, 0)
    else:
        reason = "deadline_miss" if received > local_exec_time else "queue_late"
        shared.log(f"dropped {seq} {received} {offset} {reason} {-delay}")
