from queue import Queue
from sending import main_think
from socket import *
from executor_receive import execute_receiving

import struct 
import time
import threading

clientSocket = socket(AF_INET, SOCK_DGRAM)
clientSocket.settimeout(1)
addr = ("127.0.0.1", 5677)

syncing_thread = threading.Thread(target=main_think)
exc_thread = threading.Thread(target=execute_receiving)

syncing_thread.start()
exc_thread.start()

header = "!BHBIQQQ"
header_size = struct.calcsize(header)
executor_queue =  Queue()
offset = None

while True:
    try:
        message, address = clientSocket.recvfrom(1024)
        version, msgtype, commandtype, seqNum, t1, t2, t3 = struct.unpack(header, message)
        current_time = time.time()

        if(msgtype != 2 and offset != None):
            executor_queue.put(message)
        else:
            offset = ((t2-t1)-(t3 - current_time))/2
    except timeout:
        continue


