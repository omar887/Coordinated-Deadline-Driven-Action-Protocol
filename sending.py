import time
import struct
from shared import clientSocket, addr

counter = 0
def create_message():
    version = 1
    msgtype = 1
    commandtype = 0
    seqNum = counter+1

    t1 = time.time_ns() // 1000000  
    t2=0
    t3=0
    return struct.pack("!BHBIQQQ" , version , msgtype , commandtype , seqNum , t1 , t2 , t3)

def main_think():    
    while True:  
        message = create_message()
        clientSocket.sendto(message, addr)
        time.sleep(0.25)

