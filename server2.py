from socket import *
import time
import threading
import struct
header="BHBIQQQ"
serversocket = socket(AF_INET,SOCK_DGRAM)
serversocket.bind(("",5677))
clients=[]
finished = []
def server():
    while True:
        message,clientaddress = serversocket.recvfrom(2048)
        actual = struct.unpack(header,message)
        t2 = time.time_ns() // 1000000 
        seq = actual[2]
        msg = actual[1]
        if msg ==1:
            if clientaddress not in clients:
                clients.append(clientaddress)
            t3 = time.time_ns() // 1000000  
            serversocket.sendto(struct.pack(header,2,2,0,seq,actual[5],t2,t3))
        if msg == 4:
            if seq not in finished:
                finished[seq]={}
            finished[seq[clientaddress]]=actual[5]
threading.Thread(target=server).start()
seq=0
while True:
    x = int(input("1 for list of confirmed things or 2 for sending command(time will be specified)"))
    if(x==1):
        print(list(finished))
    elif(x==2):
        y = int(input("specify the offeset (ms)"))
        commandtime = time.time_ns() // 1000000 + y  # ms
        command = struct.pack(header,2,3,1,)+"server".encode()
        for c in clients:
            serversocket.sendto(command,c)
    




