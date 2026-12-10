import shared
import time

def now_ms():
    return time.time_ns() // 1000000

def executeEvent(event,exec_time):
    local_exec_time = exec_time - shared.offset
    delay = local_exec_time - now_ms()
    if delay > 0:
        time.sleep(delay / 1000)
        print(f"executing event {event} at local time {now_ms()}")
    else:
        print("event dropped, received after planned time.")