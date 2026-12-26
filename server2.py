from socket import *
import time
import threading
import struct
header = "!BHBIQQQ"
serversocket = socket(AF_INET,SOCK_DGRAM)
serversocket.bind(("", 5677))
clients = []
finished = {}  
def server():
    while True:
        message, clientaddress = serversocket.recvfrom(2048)
        t2 = int(time.time()*1000) 
        actual = struct.unpack(header, message)
        msg = actual[1]
        seq = actual[3]
        if msg==1:
            if clientaddress not in clients:
                clients.append(clientaddress)
            t3 = int(time.time() *1000)
            send=struct.pack(header, 2,2,0,seq,actual[4],t2,t3)
            serversocket.sendto(send,clientaddress)
        elif msg == 4:
            if seq not in finished:
                finished[seq] ={}
            finished[seq][clientaddress] =actual[4]
threading.Thread(target=server).start()
seq =0
while True:
    x =int(input("1 for list of confirmed things or 2 for sending command (time will be specifed latyer)"))
    if x ==1:
        print(finished)
    elif x ==2:
        y = int(input("Specify theoffset"))
        seq += 1
        commandtime =int(time.time()*1000) +y
        print(f"sending event 3 seq={seq} execute at {commandtime}", flush=True)
        command = struct.pack(header,2,3,3,seq,commandtime,0,0)
        for c in clients:
            serversocket.sendto(command,c)