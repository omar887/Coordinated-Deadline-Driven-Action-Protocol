import time
from socket import *

pings = 1

clientSocket = socket(AF_INET, SOCK_DGRAM)
clientSocket.settimeout(1)
addr = ("127.0.0.1", 5677)

def create_message():
    start = time.time()
    pass    

    while True:  
        message = create_message()
        clientSocket.sendto(message, addr)

