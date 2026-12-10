import time
import struct
from socket import *

clientSocket = socket(AF_INET, SOCK_DGRAM)
clientSocket.settimeout(1)
addr = ("127.0.0.1", 5677)

counter = 0

def create_message():

    version = 1
    msgtype = 1
    commandtype = 0
    seqNum = counter+1

    
    t1 = time.time()*1000
    t2=0
    t3=0

    return struct.pack("!BHBIQQQ" , version , msgtype , commandtype , seqNum , t1 , t2 , t3)
    
while True:  
    message = create_message()
    clientSocket.sendto(message, addr)
    time.sleep(0.25)

