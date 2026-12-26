from socket import *
import time
import threading
import struct
import statistics
header = "!BHBIQQQ"
serversocket = socket(AF_INET,SOCK_DGRAM)
serversocket.bind(("", 5677))
clients = []
finished = {}  
targets = {}
epoch_ms = (time.time_ns() - time.monotonic_ns()) // 1000000
print(f"epoch_ms {epoch_ms}", flush=True)
def server():
    while True:
        try:
            message, clientaddress = serversocket.recvfrom(2048)
        except ConnectionResetError:
            continue
        t2 = epoch_ms + time.monotonic_ns() // 1000000 
        print(f"packet {t2} RX {clientaddress[0]}:{clientaddress[1]} {len(message)} {message.hex()}\n", end="", flush=True)
        if len(message) != struct.calcsize(header):
            continue
        actual = struct.unpack(header, message)
        msg = actual[1]
        seq = actual[3]
        if msg==1:
            if clientaddress not in clients:
                clients.append(clientaddress)
            t3 = epoch_ms + time.monotonic_ns() // 1000000
            send=struct.pack(header, 2,2,0,seq,actual[4],t2,t3)
            serversocket.sendto(send,clientaddress)
            print(f"packet {epoch_ms + time.monotonic_ns() // 1000000} TX {clientaddress[0]}:{clientaddress[1]} {len(send)} {send.hex()}\n", end="", flush=True)
        elif msg == 4:
            if seq not in finished:
                finished[seq] ={}
            finished[seq][clientaddress] =actual[5]
            print(f"confirm {seq} {clientaddress[1]} {actual[4]} {actual[5]}\n", end="", flush=True)
threading.Thread(target=server).start()
seq =0
while True:
    x =int(input("1 for list of confirmed things or 2 for sending command (time will be specifed latyer)\n"))
    if x ==1:
        print(finished)
        for s, target in targets.items():
            times = list(finished.get(s, {}).values())
            worst = max(abs(t - target) for t in times) if times else None
            print(f"verification seq={s} confirmed={len(times)} missing={len(clients)-len(times)} "
                  f"spread_ms={max(times)-min(times) if times else None} "
                  f"variance_ms2={statistics.pvariance(times) if times else None} "
                  f"worst_ms={worst} success={len(times) >= 4 and len(times) == len(clients) and worst <= 15}\n", end="", flush=True)
        print("verification complete\n", end="", flush=True)
    elif x ==2:
        y = int(input("Specify theoffset\n"))
        seq += 1
        commandtime =epoch_ms + time.monotonic_ns() // 1000000 +y
        targets[seq] = commandtime
        print(f"command {seq} {commandtime} {len(clients)} {y}\n", end="", flush=True)
        print(f"sending event 3 seq={seq} execute at {commandtime}\n", end="", flush=True)
        command = struct.pack(header,2,3,3,seq,commandtime,0,0)
        for c in clients:
            serversocket.sendto(command,c)
            print(f"packet {epoch_ms + time.monotonic_ns() // 1000000} TX {c[0]}:{c[1]} {len(command)} {command.hex()}\n", end="", flush=True)