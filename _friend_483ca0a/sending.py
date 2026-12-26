from collections import deque
import time
import threading
import shared

counter = 0
pending = deque(maxlen=16)
pending_lock = threading.Lock()


def main_think():
    global counter
    while True:
        counter = counter % 0xffffffff + 1
        t1 = shared.now_ms()
        with pending_lock:
            pending.append((counter, t1))
        shared.send(shared.clientSocket, shared.addr, shared.SYNC_REQUEST, 0, counter, t1, 0, 0)
        if counter == 1:
            shared.log(f"port {shared.clientSocket.getsockname()[1]}")
        time.sleep(0.25)
