from sending import main_think
from executor_receive import execute_receiving
from socket import timeout
import shared

import struct
import time
import threading
from collections import deque

print(f"epoch_ms {shared.epoch_ms}\n", end="", flush=True)
offsets = deque(maxlen=8)

syncing_thread = threading.Thread(target=main_think)
exc_thread = threading.Thread(target=execute_receiving)

syncing_thread.start()
exc_thread.start()

while True:
    try:
        message, address = shared.clientSocket.recvfrom(1024)
        if len(message) != shared.header_size:
            continue
        version, msgtype, commandtype, seqNum, t1, t2, t3 = struct.unpack(shared.header, message)
        current_time = shared.now_ms()  # ms
        print(f"packet {current_time} RX {address[0]}:{address[1]} {len(message)} {message.hex()}\n", end="", flush=True)

        if(msgtype != 2 and shared.offset != None):
            shared.executor_queue.put((message, current_time))
        elif msgtype == 2:
            raw = ((t2-t1)+(t3 - current_time))/2
            offsets.append(raw)
            shared.offset = round(sum(offsets)/len(offsets))
            rtt = (current_time - t1) - (t3 - t2)
            print(f"sync {seqNum} {t1} {t2} {t3} {current_time} {rtt} {raw} {shared.offset}\n", end="", flush=True)
    except timeout:
        continue
