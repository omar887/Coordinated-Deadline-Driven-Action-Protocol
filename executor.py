from main_client import offset
import time

def now_us():
    return time.time_ns() // 1000

def executeEvent(event,exec_time):
    local_exec_time = exec_time - offset
    delay = local_exec_time - now_us()
    if delay > 0:
        time.sleep(delay / 1000000)
        print(f"executing event {event} at local time {now_us()}")
    else:
        print("event dropped, received after planned time.")