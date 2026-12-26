from collections import deque
from socket import timeout
import threading
import shared
from sending import main_think, pending, pending_lock
from executor_receive import execute_receiving

offsets = deque(maxlen=8)
seen = set()


def handle(message, address, t4):
    fields = shared.packet("RX", address, message, t4)
    if not fields or address != shared.addr or fields[0] != shared.VERSION:
        return
    version, msgtype, event, seq, t1, t2, t3 = fields

    if msgtype == shared.SYNC_RESPONSE and event == 0:
        with pending_lock:
            if (seq, t1) not in pending or t3 < t2:
                return
            pending.remove((seq, t1))
        rtt = (t4 - t1) - (t3 - t2)
        raw = ((t2 - t1) + (t3 - t4)) / 2
        offsets.append(raw)
        shared.offset = round(sum(offsets) / len(offsets))
        shared.log(f"sync {seq} {t1} {t2} {t3} {t4} {rtt} {raw} {shared.offset}")

    elif msgtype == shared.ACTION_COMMAND and event == 3:
        if shared.offset is None or seq in seen:
            shared.log(f"ignored {seq} unsynchronized_or_duplicate")
            return
        seen.add(seq)
        # Freeze the estimate so scheduling and reporting use the same clock.
        shared.executor_queue.put((event, t1, seq, t4, shared.offset))


def main():
    shared.log(f"epoch_ms {shared.epoch_ms}")
    threading.Thread(target=main_think, daemon=True).start()
    threading.Thread(target=execute_receiving, daemon=True).start()
    while True:
        try:
            message, address = shared.clientSocket.recvfrom(1024)
            handle(message, address, shared.now_ms())
        except (timeout, ConnectionResetError):
            # Windows can report an unreachable UDP peer after the server exits.
            continue


if __name__ == "__main__":
    main()
