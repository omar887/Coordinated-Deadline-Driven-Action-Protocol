from queue import Queue
from socket import AF_INET, SOCK_DGRAM, socket
import os
import struct
import threading
import time

VERSION = 2
SYNC_REQUEST, SYNC_RESPONSE, ACTION_COMMAND, ACTION_CONFIRM = 1, 2, 3, 4
header = "!BHBIQQQ"
header_size = struct.calcsize(header)
port = 5677
addr = (os.getenv("CDDAP_HOST", "127.0.0.1"), port)

clientSocket = socket(AF_INET, SOCK_DGRAM)
clientSocket.settimeout(1)
executor_queue = Queue()
offset = None
log_lock = threading.Lock()
# Keep an epoch timestamp, but don't let a wall-clock correction move a pending deadline.
epoch_ms = (time.time_ns() - time.monotonic_ns()) // 1_000_000


def now_ms():
    return epoch_ms + time.monotonic_ns() // 1_000_000


def log(line):
    with log_lock:
        print(line, flush=True)


def packet(direction, peer, message, timestamp):
    # Log even rejected packets, before handing them to the protocol.
    fields = None
    if len(message) == header_size:
        fields = struct.unpack(header, message)
    log(f"packet {timestamp} {direction} {peer[0]}:{peer[1]} {len(message)} {message.hex()}")
    return fields


def send(sock, peer, *fields):
    message = struct.pack(header, VERSION, *fields)
    timestamp = now_ms()
    sock.sendto(message, peer)
    packet("TX", peer, message, timestamp)
