# Reproducing the CDDAP tests

Use an isolated Linux network namespace on a single host. Reference environment was Ubuntu 22.04 WSL2, Python 3.10.12, Linux 6.18.33.2, tc 6.12.0 and tcpdump 4.99.1. Run from the repository root. Leave CDDAP_HOST unset. No external application traffic is needed.

```sh
python3 -B -m unittest discover tests -v
sudo unshare -n python3 -B tests/run_tests.py
```

The suite runs for about seven minutes and calls the analysis and capture checks automatically. It stops on a setup or capture error. On a timing failure the CSV reports remain available and the analysis returns a nonzero status. The output directory is printed at startup. Make sure it is writable when regenerating files from a different user account.

### Ubuntu 22.04 with older tc

The distribution's tc 5.15 rejected the seed option. To use a temporary build without replacing system tc, install the listed build prerequisites and run these steps on Linux. Use an appropriate local installation of tc 6.12 or newer if already available.

```sh
sudo apt-get install build-essential bison flex pkg-config libmnl-dev zlib1g-dev curl tcpdump iproute2
work=$(mktemp -d)
(
  set -e
  cd "$work"
  base=https://cdn.kernel.org/pub/linux/utils/net/iproute2
  file=iproute2-6.12.0.tar.xz
  curl -fsSLO "$base/$file"
  curl -fsSL "$base/sha256sums.asc" | grep " $file$" | sha256sum -c -
  tar -xf "$file"
  cd iproute2-6.12.0
  ./configure
  make -j4 SUBDIRS='lib tc'
)
sudo env PATH="$work/iproute2-6.12.0/tc:/usr/sbin:/usr/bin:/sbin:/bin" unshare -n python3 -B tests/run_tests.py
```

### Network profiles

The runner brings up only loopback in the private namespace. It records the actual commands, active qdiscs, counters and cleanup in each network.txt. These are separate profiles. Remove the root after each impaired profile. No qdisc is added for baseline.

```sh
ip link set lo up
s=36101
# Symmetric, 50 ms each way
tc qdisc add dev lo root netem delay 50ms
tc qdisc del dev lo root
# Jitter
tc qdisc add dev lo root netem delay 40ms 20ms seed $s
tc qdisc del dev lo root
# Loss, then five additional late probes
tc qdisc add dev lo root netem loss gemodel 4.736842% 90% 100% 0% seed $s
tc qdisc change dev lo root netem delay 400ms loss gemodel 4.736842% 90% 100% 0% seed $s
tc qdisc del dev lo root
# Asymmetric, client to server 20 ms and server to client 60 ms
tc qdisc add dev lo root handle 1: prio bands 3
tc qdisc add dev lo parent 1:1 handle 10: netem delay 20ms
tc filter add dev lo parent 1: protocol ip prio 1 u32 match ip dport 5677 0xffff flowid 1:1
tc qdisc add dev lo parent 1:2 handle 20: netem delay 60ms
tc filter add dev lo parent 1: protocol ip prio 2 u32 match ip sport 5677 0xffff flowid 1:2
tc qdisc del dev lo root
```

The handout's literal `loss 5% burst 10%` was attempted in an isolated namespace and rejected by tc with `What is "burst"?`. The [netem manual](https://man7.org/linux/man-pages/man8/tc-netem.8.html) describes the Gilbert–Elliott option. We take 10% as the probability of remaining in the bad state. Exit probability is 90%, entry probability is 0.05 × 0.90 / 0.95, and only the bad state drops packets. The expected loss is about 5%. The instructor may intend a different meaning for burst. Seeds control random impairments while scheduler timing and packet order vary.

### How to read the evidence

Each of five seeds (36101–36105) starts fresh processes in each profile. There are 50 clients, a three-second warm-up with at least eight received samples each, 50 commands at 200 ms intervals, 500 ms lead and 1.2 s settling time. The loss profile then sends five extra commands with a valid 300 ms lead but a 400 ms path delay. Each probe is counted separately from normal executions.

- The baseline requires spread ≤5 ms and worst absolute error ≤15 ms. Symmetric delay requires error ≤15 ms and a sanity check of 90–110 ms mean RTT. Jitter requires error ≤25 ms and correct rolling estimates. All three require every client to execute and confirm each command.
- Loss requires all received probes to be dropped, at least one drop per probe sequence, and at least four normal executions per command. An absent datagram is different from a received but rejected action. Server success remains stricter than the loss test because missing confirmations preclude complete verification.
- Asymmetric delay is a measurement without its own numerical grade. Compare its independent target errors against the general ±15 ms goal. All scenarios validate sync calculations, expected IDs, reported times and server statistics.
- The server measures normalized start times. The analyzer uses local start plus the server's logged epoch anchor minus the client's logged anchor. Processes share the same kernel monotonic clock. That gives an independent check even when path asymmetry biases the client's estimate.
- Per-run `logs.tar.gz` contains server, client and tcpdump logs. A packet line holds timestamp in ms, TX/RX, peer, byte count and hex payload. Extract with `tar -xzf logs.tar.gz` in that run's folder. `sync.csv` holds raw and rolling samples. `actions.csv` includes every expected client and sequence, including missing outcomes. `commands.csv` has per-command spread, variance and counts. `traffic.pcap` opens in Wireshark with `udp.port == 5677`.
- `runs.csv` and `results.json` summarize every run. `summary.csv` reports min/median/max. RTT variance uses the population formula through the last regular deadline. The reported drop percentage divides deadline misses by all received actions including probes. Inspect the separate probe count to measure rejection of delayed arrivals.
- Captures are on loopback at packet delivery. Packet observation time and application time can differ. Verify the exact command and confirmation timestamps in the payload. Example frames are listed in baseline/36101/excerpt.csv.

### Regenerate from raw evidence

```sh
r=tests/results/2026-12-26_06-20-46
python3 -B tests/analyze.py "$r"
python3 -B tests/check_pcaps.py "$r"
python3 -m pip install matplotlib
python3 -B tests/plot_results.py "$r"
```

The plot script also works on Windows. The saved plots were produced with Matplotlib 3.11.2. Baseline and symmetric runs still use seed labels to pair repetitions, but their delays are fixed. Keep archived December 25 results separate from the revised format.
