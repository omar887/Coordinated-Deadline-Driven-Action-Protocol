import time
from socket import *

clientSocket = socket(AF_INET, SOCK_DGRAM)
clientSocket.settimeout(1)
addr = ("127.0.0.1", 5677)

def create_message():
    start = time.time()
    

while True:  
    message = create_message()
    clientSocket.sendto(message, addr)
    time.sleep(0.25)

