from main_client import offset
import time

def executeEvent(event,exec_time):
    local_exec_time = exec_time + offset
    if(local_exec_time > time.time()):
        time.sleep(local_exec_time - time.time())
        print(f"executing event {event} at local time {time.time()}")
    else:
        print("event dropped, received after planned time.")