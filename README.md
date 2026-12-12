# Coordinated Deadline-Driven Action Protocol (v2)

A small UDP protocol where a server tells one or more clients to perform an
action at a specific future time. Each client keeps its clock synchronized
with the server, schedules the command against the server's clock, executes
it at the deadline, and sends back a confirmation with the actual execution
time.

## Running Locally

1. Clone the repo:

   ```bash
   git clone https://github.com/omar887/Coordinated-Deadline-Driven-Action-Protocol.git
   cd Coordinated-Deadline-Driven-Action-Protocol
   ```

2. Start the server in one terminal:

   ```bash
   python3 server2.py
   ```

3. Start one or more clients, each in its own terminal:

   ```bash
   python3 main_client.py
   ```

4. In the server terminal, enter **2** to send a command, then enter how many
   milliseconds in the future it should run.

5. Each client executes the command at the deadline and sends a confirmation.
   Enter **1** in the server terminal to print the confirmed execution times.

6. Stop the clients and the server with `Ctrl+C`.
