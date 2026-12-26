"""Fast regression checks. Run from the repository root with python -m unittest discover tests."""
import struct
import unittest
from unittest.mock import patch

import executor
import main_client
import sending
import server2
import shared


def message(kind, seq=1, event=0, t1=100, t2=110, t3=110):
    return struct.pack(shared.header, shared.VERSION, kind, event, seq, t1, t2, t3)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.log = patch("shared.log").start()
        self.send = patch("shared.send").start()
        self.addCleanup(patch.stopall)
        shared.offset = None
        sending.pending.clear()
        sending.counter = 0
        main_client.offsets.clear()
        main_client.seen.clear()
        server2.commands.clear()
        server2.clients.clear()

    def test_increment(self):
        with patch("shared.clientSocket"), patch("sending.time.sleep", side_effect=[None, None, StopIteration]):
            self.assertRaises(StopIteration, sending.main_think)
        self.assertEqual([c.args[4] for c in self.send.call_args_list], [1, 2, 3])

    def test_rolling_and_matching(self):
        self.assertEqual(shared.header_size, 32)
        for seq in range(1, 10):
            sending.pending.append((seq, 100))
            reply = message(2, seq, t2=110+seq, t3=110+seq)
            main_client.handle(reply, shared.addr, 120)
            main_client.handle(reply, shared.addr, 120)
        self.assertEqual(list(main_client.offsets), list(range(2, 10)))
        self.assertEqual(shared.offset, 6)

    def test_dispatch(self):
        cmd = message(3, event=3)
        with patch.object(shared.executor_queue, "put") as put:
            main_client.handle(cmd, shared.addr, 100)
            self.assertIsNone(shared.offset)
            shared.offset = 3
            for data in [b"short", cmd + b"x", message(4), message(7), message(3, event=9)]:
                main_client.handle(data, shared.addr, 100)
            main_client.handle(cmd, ("127.0.0.1", 1111), 100)
            main_client.handle(cmd, shared.addr, 100)
            main_client.handle(cmd, shared.addr, 100)
            put.assert_called_once_with((3, 100, 1, 100, 3))

    def test_exact_deadline(self):
        with patch("shared.now_ms", return_value=990):
            executor.executeEvent(3, 1000, 7, 990, 10)
        self.send.assert_called_once_with(shared.clientSocket, shared.addr, 4, 3, 7, 990, 1000, 0)

    def test_expiration(self):
        with patch("shared.now_ms", return_value=1005):
            executor.executeEvent(3, 1000, 7, 1001, 0)
            self.assertIn("deadline_miss", self.log.call_args.args[0])
            executor.executeEvent(3, 1000, 8, 999, 0)
            self.assertIn("queue_late", self.log.call_args.args[0])
        self.send.assert_not_called()

    def test_frozen_offset(self):
        shared.offset = -10
        with patch("shared.now_ms", side_effect=[1000, 1500]), patch("executor.time.sleep") as sleep:
            executor.executeEvent(3, 1510, 1, 1000, 10)
            sleep.assert_called_once_with(0.5)
        self.assertEqual(self.send.call_args.args[-3:], (1500, 1510, 0))

    def test_server(self):
        for lead in [299, 1001]:
            server2.send_command(lead)
        self.assertFalse(server2.commands)
        for port in range(4):
            server2.clients.add(("127.0.0.1", port))
        server2.send_command(500)
        target, expected, replies = server2.commands[1]
        self.assertFalse(server2.verify(1))
        for address in expected:
            replies[address] = (target, target + address[1])
        self.assertTrue(server2.verify(1))
        self.assertIn("variance_ms2=1.25", self.log.call_args.args[0])
        replies[address] = (target, target + 16)
        self.assertFalse(server2.verify(1))


if __name__ == "__main__":
    unittest.main()
