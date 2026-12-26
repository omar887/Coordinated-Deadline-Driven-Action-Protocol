from queue import Queue
from socket import *
import struct

# Shared imports
header = "!BHBIQQQ"
header_size = struct.calcsize(header)

clientSocket = socket(AF_INET, SOCK_DGRAM)
clientSocket.settimeout(1)
addr = ("127.0.0.1", 5677)

executor_queue = Queue()
offset = None
