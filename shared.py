from queue import Queue
from socket import *
import struct
import time

# Shared imports
header = "!BHBIQQQ"
header_size = struct.calcsize(header)

clientSocket = socket(AF_INET, SOCK_DGRAM)
clientSocket.settimeout(1)
addr = ("127.0.0.1", 5677)

executor_queue = Queue()
offset = None

epoch_ms = (time.time_ns() - time.monotonic_ns()) // 1000000
def now_ms():
    return epoch_ms + time.monotonic_ns() // 1000000
