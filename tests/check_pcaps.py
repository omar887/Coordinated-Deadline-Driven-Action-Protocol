"""Check tcpdump's Ethernet/IPv4 loopback captures against the application evidence."""
import csv
from pathlib import Path
import struct
import sys
import tarfile

from analyze import save


def packets(path):
    with path.open("rb") as f:
        header = f.read(24)
        if header[:4].hex() != "d4c3b2a1" or int.from_bytes(header[20:], "little") != 1:
            raise ValueError(f"Expected Linux tcpdump -i lo pcap: {path}")
        frame = 0
        while record := f.read(16):
            frame += 1
            sec, us, size, original = struct.unpack("<IIII", record)
            data = f.read(size)
            if size != original or len(data) != 74 or data[14] != 69 or data[23] != 17:
                raise ValueError(f"Unexpected frame {frame} in {path}")
            src, dst, length = struct.unpack("!HHH", data[34:40])
            version, kind, event, seq, t1, t2, t3 = struct.unpack("!BHBIQQQ", data[42:])
            if version != 2 or length != 40 or (src != 5677 and dst != 5677):
                raise ValueError(f"Bad packet {frame} in {path}")
            yield dict(frame=frame, time_us=sec*1000000+us, src=src, dst=dst, kind=kind,
                       event=event, seq=seq, t1=t1, t2=t2, t3=t3, payload=data[42:].hex())


def check(folder):
    with (folder / "actions.csv").open() as f:
        rows = list(csv.DictReader(f))
    port = int(rows[0]["port"])
    commands = {(int(r["port"]), int(r["seq"])): int(r["target_ms"])
                for r in rows if r["received_ms"]}
    confirms = {(int(r["port"]), int(r["seq"])): (int(r["local_ms"]), int(r["reported_ms"]))
                for r in rows if r["confirmed"] == "1"}
    counts = [0] * 5
    example = []
    for p in packets(folder / "traffic.pcap"):
        kind, seq = p["kind"], p["seq"]
        counts[kind] += 1
        if kind == 3:
            if commands.pop((p["dst"], seq)) != p["t1"]:
                raise ValueError("Mismatched deadline")
        elif kind == 4:
            if confirms.pop((p["src"], seq)) != (p["t1"], p["t2"]):
                raise ValueError("Mismatched confirmation")
        if seq == 1 and port in (p["src"], p["dst"]):
            example.append(p)
    if commands or confirms or min(counts[1:]) == 0:
        raise ValueError(f"Missing packets in {folder}")
    with tarfile.open(folder / "logs.tar.gz") as tar:
        log = tar.extractfile("capture.log").read().decode().splitlines()
        dropped = int(next(l.split()[0] for l in log if "dropped by kernel" in l))
    if folder.parent.name == "baseline":
        save(folder / "excerpt.csv", example)
    return dict(scenario=folder.parent.name, seed=folder.name, sync_requests=counts[1],
                sync_responses=counts[2], commands=counts[3], confirmations=counts[4],
                kernel_drops=dropped)


def main(root):
    rows = [check(p.parent) for p in sorted(root.glob("*/*/traffic.pcap"))]
    save(root / "captures.csv", rows)
    print(len(rows), "captures verified,", sum(r["kernel_drops"] for r in rows), "kernel drops")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
