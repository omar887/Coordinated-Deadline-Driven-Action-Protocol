import threading
from main_client import executor_queue,header,header_size
from executor import executeEvent
import struct
import time

def execute_receiving():
    while(True):
        if(executor_queue):
            msg = executor_queue.pop()
            fields = struct.unpack(header, msg[:header_size])
            event = fields[2]
            exec_time = fields[4]
            threading.Thread(target=executeEvent, args = (event,exec_time))
