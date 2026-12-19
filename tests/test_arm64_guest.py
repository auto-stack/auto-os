"""OS-103 controls. No virtualization, host desktop, compiler or network needed."""

import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

from scripts import probe_arm64_guest as probe


class PrivateRound(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory(dir=probe.SCOPE))
        self.root = Path(temp)
        self.enterContext(mock.patch.object(probe, "SCOPE", self.root))
        self.out = self.root / "one"


class Paths(PrivateRound):
    def test_reuse_and_escape(self):
        probe.new_round(self.out)
        self.assertEqual(self.out.stat().st_mode & 0o777, 0o700)
        for path in (self.out, self.root / "../bad", self.root / "disk,format=raw",
                     self.root / ("s" * 90)):
            with self.assertRaises((ValueError, FileExistsError)):
                probe.new_round(path)

    def test_open_scope(self):
        self.root.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private"):
            probe.new_round(self.out)

    def test_stale_socket(self):
        probe.new_round(self.out)
        with socket.socket(socket.AF_UNIX) as stale:
            stale.bind(str(self.out / "qmp.sock"))
            with self.assertRaisesRegex(ValueError, "existing QMP"):
                probe.launch(self.out, {})
            self.assertTrue((self.out / "qmp.sock").is_socket())

    def test_headless_isolation(self):
        args = probe.machine(self.out, "round", "none")
        for flag, value in {"-accel": "kvm", "-machine": "virt", "-cpu": "host",
                            "-nic": "none", "-display": "none"}.items():
            self.assertEqual(args.count(flag), 1)
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertIn("-S", args)
        self.assertIn("-nodefaults", args)
        self.assertFalse(set(args) & {"-net", "-drive", "-virtfs", "-spice", "-daemonize"})


# The child owns the Unix socket, uses real command IDs and deliberately emits
# events between responses. None of these test records are accepted by the CLI.
SERVER = """
import json, socket, sys, time
path, name, fault = sys.argv[1:]
s = socket.socket(socket.AF_UNIX)
s.bind(path)
s.listen(1)
if fault == 'exit':
    sys.exit(4)
client, _ = s.accept()
def send(obj):
    client.sendall((json.dumps(obj) + chr(13) + chr(10)).encode())
if fault == 'timeout':
    time.sleep(15)
send({} if fault == 'hello' else {'QMP': {'version': {}, 'capabilities': []}})
for line in client.makefile('rb'):
    req = json.loads(line)
    cmd = req['execute']
    value = {}
    if cmd == 'query-kvm':
        value = {'present': True, 'enabled': True}
        if fault == 'missing':
            del value['enabled']
        if fault in ('disabled', 'number', 'string'):
            value['enabled'] = {'disabled': False, 'number': 1, 'string': 'true'}[fault]
        if fault == 'absent':
            value['present'] = False
    if cmd == 'query-status':
        value = {'running': False, 'status': 'paused' if fault == 'state' else 'prelaunch'}
    if cmd == 'query-name':
        value = {'name': 'old' if fault == 'round' else name}
    send({'event': 'TEST'})
    reply = {'return': value, 'id': 'bad' if fault == 'id' else req['id']}
    if fault == 'error':
        reply['error'] = {'class': 'GenericError'}
    send(reply)
    if cmd == 'quit':
        break
"""


class Handshake(PrivateRound):
    def run_child(self, fault):
        directory = self.root / fault
        probe.new_round(directory)
        record = {}
        self.addCleanup(self.assert_reaped, record)

        def fake_machine(directory, name, display):
            return [sys.executable, "-B", "-c", SERVER, str(directory / "qmp.sock"), name, fault]

        with mock.patch.object(probe, "machine", fake_machine):
            probe.launch(directory, record)
        return record

    def assert_reaped(self, record):
        self.assertIsInstance(record["exit"], int)
        with self.assertRaises(ChildProcessError):
            os.waitpid(record["pid"], os.WNOHANG)

    def test_order_and_quit(self):
        r = self.run_child("valid")
        self.assertEqual([msg["execute"] for msg in r["qmp"] if "execute" in msg],
                         ["qmp_capabilities", "query-kvm", "query-status", "query-name", "quit"])
        self.assertEqual(r["exit"], 0)
        self.assertNotIn("forced_stop", r)

    def test_no_fallback(self):
        for fault in ("absent", "missing", "disabled", "number", "string"):
            with self.subTest(fault=fault), self.assertRaisesRegex(ValueError, "KVM inactive"):
                self.run_child(fault)

    def test_misleading_ready(self):
        for fault, reason in (("hello", "greeting"), ("id", "wrong QMP id"), ("error", "QMP error"),
                              ("state", "initial QEMU state"), ("round", "wrong QEMU round"),
                              ("exit", "QEMU stopped|QMP closed")):
            with self.subTest(fault=fault), self.assertRaises((ValueError, ConnectionResetError)) as e:
                self.run_child(fault)
            if isinstance(e.exception, ValueError):
                self.assertRegex(str(e.exception), reason)

    def test_stalled_peer(self):
        with mock.patch.object(probe, "START", .3), self.assertRaises(TimeoutError):
            self.run_child("timeout")

    def test_other_process(self):
        path = self.root / "peer.sock"
        proc = mock.Mock(pid=-1, returncode=None)
        proc.poll.return_value = None
        with socket.socket(socket.AF_UNIX) as server, socket.socket(socket.AF_UNIX) as client:
            server.bind(str(path))
            server.listen(1)
            with self.assertRaisesRegex(ValueError, "QMP peer"):
                probe.connect(client, path, proc, time.monotonic() + 1)


if __name__ == "__main__":
    unittest.main()
