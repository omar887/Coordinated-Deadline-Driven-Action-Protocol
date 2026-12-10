from sending import main_think
from executor_receive import execute_receiving
from socket import timeout
import shared

import struct
import time
import threading

syncing_thread = threading.Thread(target=main_think)
exc_thread = threading.Thread(target=execute_receiving)

syncing_thread.start()
exc_thread.start()

while True:
    try:
        message, address = shared.clientSocket.recvfrom(1024)
        version, msgtype, commandtype, seqNum, t1, t2, t3 = struct.unpack(shared.header, message)
        current_time = time.time_ns() // 1000000  # ms

        if(msgtype != 2 and shared.offset != None):
            shared.executor_queue.put(message)
        else:
            shared.offset = ((t2-t1)-(t3 - current_time))//2
    except timeout:
        continue
