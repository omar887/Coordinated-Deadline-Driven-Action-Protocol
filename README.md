# Coordinated Deadline-Driven Action Protocol (CDDAP v2)

The server sends each registered UDP endpoint a common future deadline. Each client averages up to eight offset measurements, waits on its own clock and reports its local start and server-time estimate. Event 3 is a simulated action.

- [Full RFC](docs/Network_RFC.pdf) and [four-page Mini-RFC](docs/Mini_RFC.pdf)
- [LaTeX source](docs/Network_RFC.tex) and [compact entry point](docs/Mini_RFC.tex)
- [Test instructions and Linux commands](tests/README.md)
- [Experimental report](docs/Experimental_Report.pdf) and [discussion guide](docs/discussion-guide.md)
- [Latest results](tests/results/2026-12-26_06-20-46/runs.csv), [min/median/max](tests/results/2026-12-26_06-20-46/summary.csv), [plots](tests/results/2026-12-26_06-20-46/graphs/CDDAP-results.pdf) and [packet checks](tests/results/2026-12-26_06-20-46/captures.csv)

## Local demonstration

Use Python 3.10 or newer. On Windows use `python` where the examples show `python3`. The application uses only the standard library.

1. Run `python3 server2.py` in a terminal.
2. Run `python3 main_client.py` in each of at least four other terminals. Default destination is 127.0.0.1:5677. For multiple machines set `CDDAP_HOST` to the server's IPv4 address on each client before launch.
3. Wait for sync lines, enter `2` then `500` in the server terminal. Valid leads are 300–1,000 ms.
4. After the deadline and return trip, enter `1` to see server verification. Check confirmed, missing, worst error, spread and variance. The server counts a command as successful when all registered endpoints confirm, at least four participated and reported errors are within 15 ms. This check depends on the clients' clock estimates.
5. Stop clients with Ctrl+C and the server with `0`. Restart clients when restarting the server. There is no session reset packet.

## Testing

Use Linux or WSL2 then run this command:

```sh
python3 -B -m unittest discover tests -v
sudo unshare -n python3 -B tests/run_tests.py
```
