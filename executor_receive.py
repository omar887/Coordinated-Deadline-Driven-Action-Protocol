import threading
from shared import executor_queue
from executor import executeEvent


def execute_receiving():
    while True:
        command = executor_queue.get()
        threading.Thread(target=executeEvent, args=command, daemon=True).start()
