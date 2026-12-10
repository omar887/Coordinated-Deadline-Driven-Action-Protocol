from queue import Queue
import struct 

header = "!BHBIQQQ"
header_size = struct.calcsize(header)
executor_queue =  Queue()
offset = None