from socket import AF_INET, SOCK_DGRAM, socket
import statistics
import threading
import shared

serversocket = socket(AF_INET, SOCK_DGRAM)
clients = set()
commands = {}
lock = threading.Lock()


def server():
    while True:
        try:
            message, address = serversocket.recvfrom(2048)
        except ConnectionResetError:
            continue  # Windows can report a client that has already closed.
        t2 = shared.now_ms()
        fields = shared.packet("RX", address, message, t2)
        if not fields or fields[0] != shared.VERSION:
            continue
        version, msg, event, seq, t1, reported, unused = fields
        if msg == shared.SYNC_REQUEST and event == 0:
            with lock:
                clients.add(address)
            shared.send(serversocket, address, shared.SYNC_RESPONSE, 0,
                        seq, t1, t2, shared.now_ms())
        elif msg == shared.ACTION_CONFIRM and event == 3:
            with lock:
                if seq in commands:
                    target, expected, replies = commands[seq]
                    if address in expected and address not in replies:
                        replies[address] = (t1, reported)
                        shared.log(f"confirm {seq} {address[1]} {t1} {reported}")


def send_command(lead):
    if not 300 <= lead <= 1000:
        shared.log("Lead time must be 300 to 1000 ms")
        return
    with lock:
        seq = len(commands) + 1
        expected = clients.copy()
        target = shared.now_ms() + lead
        commands[seq] = (target, expected, {})
    shared.log(f"command {seq} {target} {len(expected)} {lead}")
    for address in expected:
        shared.send(serversocket, address, shared.ACTION_COMMAND, 3, seq, target, 0, 0)


def verify(seq):
    target, expected, replies = commands[seq]
    times = [reported for local, reported in replies.values()]
    missing = len(expected) - len(times)
    spread = max(times) - min(times) if times else None
    variance = statistics.pvariance(times) if times else None
    error = max(abs(t - target) for t in times) if times else None
    success = len(times) >= 4 and missing == 0 and error <= 15
    shared.log(f"verification seq={seq} confirmed={len(times)} missing={missing} "
               f"spread_ms={spread} variance_ms2={variance} worst_ms={error} success={success}")
    return success


def main():
    serversocket.bind(("", shared.port))
    shared.log(f"epoch_ms {shared.epoch_ms}")
    threading.Thread(target=server, daemon=True).start()
    shared.log("1 = verify commands, 2 = send command followed by lead (ms), 0 = exit")
    while True:
        choice = input().strip()
        if choice == "1":
            with lock:
                for seq in commands:
                    verify(seq)
                shared.log("verification complete")
        elif choice == "2":
            try:
                send_command(int(input()))
            except ValueError:
                shared.log("Enter an integer lead in ms")
        elif choice == "0":
            break


if __name__ == "__main__":
    main()
