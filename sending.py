import time
import struct
from shared import clientSocket, addr, now_ms

counter = 0
def create_message():
    global counter
    counter += 1
    version = 2
    msgtype = 1
    commandtype = 0
    seqNum = counter

    t1 = now_ms()
    t2=0
    t3=0
    return struct.pack("!BHBIQQQ" , version , msgtype , commandtype , seqNum , t1 , t2 , t3)

def main_think():    
    while True:  
        message = create_message()
        clientSocket.sendto(message, addr)
        print(f"packet {now_ms()} TX {addr[0]}:{addr[1]} {len(message)} {message.hex()}\n", end="", flush=True)
        if counter == 1:
            print(f"port {clientSocket.getsockname()[1]}\n", end="", flush=True)
        time.sleep(0.25)

