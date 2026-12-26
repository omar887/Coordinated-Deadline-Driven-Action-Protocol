import threading
from shared import executor_queue, header, header_size
from executor import executeEvent
import struct
import time

def execute_receiving():
    while(True):
        msg, received = executor_queue.get() # waits until queue is non-empty, concurrently safe
        fields = struct.unpack(header, msg[:header_size])
        event = fields[2]
        seq = fields[3]
        exec_time = fields[4]
        threading.Thread(target=executeEvent, args = (event,exec_time,seq,received)).start()
