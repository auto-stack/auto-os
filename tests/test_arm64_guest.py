"""OS-103 controls. No virtualization, host desktop, compiler or network needed."""

import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import probe_arm64_guest as probe
import prepare_arm64_guest as prepare
import reconcile_s5bk as reconcile


class PrivateRound(unittest.TestCase):
    def setUp(self):
        base = probe.SCOPE if probe.SCOPE.is_dir() else probe.ARTIFACTS_ROOT
        temp = self.enterContext(tempfile.TemporaryDirectory(dir=base))
        self.root = Path(temp)
        self.root.chmod(0o700)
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

    def test_custom_scope_validation(self):
        self.assertEqual(probe.resolve_scope(str(self.root)), self.root)
        for bad in ("relative/path", "/tmp/outside-scope",
                    str(probe.ARTIFACTS_ROOT),
                    str(probe.ARTIFACTS_ROOT / "../escape")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                probe.resolve_scope(bad)
        link = self.root / "sym"
        link.symlink_to(self.root)
        with self.assertRaisesRegex(ValueError, "symlink"):
            probe.resolve_scope(str(link))

    def test_stale_socket(self):
        probe.new_round(self.out)
        with socket.socket(socket.AF_UNIX) as stale:
            stale.bind(str(self.out / "qmp.sock"))
            with self.assertRaisesRegex(ValueError, "existing QMP"):
                probe.launch(self.out, {})
            self.assertTrue((self.out / "qmp.sock").is_socket())

    def test_root_from_initrd(self):
        for desktop in (False, True):
            guest = dict(bundle=self.root, layer=self.root / "test.qcow2",
                         desktop=desktop, init="/nix/store/system/init")
            args = probe.boot_args(self.out, "os103-abcd", guest)
            line = args[args.index("-append") + 1].split()
            self.assertEqual([s for s in line if s.startswith("root=")], ["root=fstab"])
            self.assertIn("console=ttyAMA0", line)
            self.assertEqual("virtio-gpu-pci" in args, desktop)
            self.assertEqual(any("console.sock" in arg for arg in args), desktop)
        probe.new_round(self.out)
        (self.out / "console.sock").touch()
        with self.assertRaisesRegex(ValueError, "private console"):
            probe.boot_args(self.out, "os103-abcd", guest)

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
running = False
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
    if cmd == 'cont':
        running = True
    if cmd == 'query-status' and running:
        value = {'running': True, 'status': 'running'}
    if cmd == 'query-name':
        value = {'name': 'old' if fault == 'round' else name}
    send({'event': 'TEST'})
    reply = {'return': value, 'id': 'bad' if fault == 'id' else req['id']}
    if fault == 'error':
        reply['error'] = {'class': 'GenericError'}
    send(reply)
    if running and cmd == 'query-status':
        with open('serial.log', 'w') as stream:
            print('OS103', name[6:], 'aarch64 /nix/store/test empty 6.1',
                  '12345678-1234-1234-1234-123456780000', file=stream)
        send({'event': 'SHUTDOWN', 'data': {'guest': fault != 'host', 'reason': 'guest-shutdown'}})
        break
    if cmd == 'quit':
        break
"""


class Handshake(PrivateRound):
    def run_child(self, fault):
        directory = self.root / fault
        probe.new_round(directory)
        record = {}
        self.addCleanup(self.assert_reaped, record)

        guest = None
        if fault in ("guest", "host", "disabled-boot"):
            (directory / "serial.log").touch()
            guest = dict(desktop=False, previous="empty", init="/nix/store/test/init",
                         bundle=self.root, layer=directory / "layer")

        def fake_machine(directory, name, display):
            fault_name = "disabled" if fault == "disabled-boot" else fault
            return [sys.executable, "-B", "-c", SERVER, str(directory / "qmp.sock"), name, fault_name]

        with mock.patch.object(probe, "machine", fake_machine), mock.patch.object(
                probe, "boot_args", return_value=[]):
            probe.launch(directory, record, guest)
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

    def test_guest_shutdown_and_kvm(self):
        record = self.run_child("guest")
        self.assertEqual(record["userspace"]["arch"], "aarch64")
        self.assertEqual(record["exit"], 0)
        with self.assertRaisesRegex(ValueError, "host shutdown"):
            self.run_child("host")
        with self.assertRaisesRegex(ValueError, "KVM inactive"):
            self.run_child("disabled-boot")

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


class Export(PrivateRound):
    def test_changed_or_unexpected_inputs(self):
        self.enterContext(mock.patch.object(prepare, "SCOPE", self.root))
        probe.new_round(self.out)
        module = self.out / "module"
        module.write_bytes(b"original")
        source = {"sha256": {"module": probe.digest(module)}}
        probe.write_json(self.out / "source.json", source)
        prepare.verify(self.out, source)
        module.write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "differs"):
            prepare.verify(self.out, source)
        module.write_bytes(b"original")
        (self.out / "extra").touch()
        with self.assertRaisesRegex(ValueError, "differs"):
            prepare.verify(self.out, source)

    def test_counter_binding(self):
        self.enterContext(mock.patch.object(prepare, "SCOPE", self.root))
        candidate = self.root / "candidate"
        package = candidate / "counter"
        (package / "bin").mkdir(parents=True)
        elf = package / "bin/autonix-counter"
        manifest = package / "package-manifest.json"
        receipt = candidate / "counter.release.json"

        def stage(machine):
            elf.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + machine)
            shared = dict(app_id="counter", arch="aarch64", abi="aarch64-unknown-linux-gnu",
                          entry="bin/autonix-counter", services=[], render_modes=["independent"],
                          source_sha256="f" * 64, elf_sha256=probe.digest(elf))
            manifest.write_text(json.dumps(dict(schema="auto.app/1", engine="a2r", **shared)))
            receipt.write_text(json.dumps(dict(schema="auto.release/1", **shared,
                                               signature_status="spark-arm64-dev-unsigned",
                                               manifest_sha256=probe.digest(manifest))))
            return probe.digest(receipt)

        with self.assertRaisesRegex(ValueError, "wrong Counter ELF"):
            prepare.verified_counter(stage(b"\x3e\x00"))
        expected = stage(b"\xb7\x00")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            prepare.verified_counter("0" * 64)
        interp = "[Requesting program interpreter: /lib/ld-linux-aarch64.so.1]"
        with mock.patch.object(prepare, "capture", return_value=interp) as readelf:
            with self.assertRaisesRegex(ValueError, "dependencies"):
                prepare.verified_counter(expected)
            readelf.return_value += "\n (NEEDED) Shared library: [libc.so.6]"
            self.assertEqual(prepare.verified_counter(expected)[0], elf.read_bytes())


class Bundle(PrivateRound):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(probe, "STORE", self.root))
        self.bundle = self.root / ("a" * 32 + "-os103-probe")
        self.bundle.mkdir()
        source = {"distro": probe.DISTRO, "sha256": {
            "flake.lock": probe.LOCK, "upstream/modules/desktop-cosmic.nix": probe.DESKTOP}}
        self.source_sha = hashlib.sha256((json.dumps(source, indent=2, sort_keys=True)
                                          + "\n").encode()).hexdigest()
        self.meta = dict(system="aarch64-linux", machine="virt", profile="probe", root="/dev/vda",
                         init="/nix/store/" + "b" * 32 + "-nixos-system-test/init", console="ttyAMA0",
                         drivers=["virtio_pci", "virtio_blk", "ext4"], source=source,
                         cosmic=False, greeter=False, disk="raw")
        disk = bytearray(2048)
        disk[1080:1082] = b"\x53\xef"
        disk[1144:1149] = b"os103"
        (self.bundle / "Image").write_bytes(bytes(56) + b"ARM\x64")
        (self.bundle / "initrd").write_bytes(b"initrd")
        (self.bundle / "root.raw").write_bytes(disk)
        self.seal()

    def seal(self):
        self.bundle.chmod(0o700)
        for f in self.bundle.iterdir():
            f.chmod(0o600)
        (self.bundle / "manifest.json").write_text(json.dumps(self.meta))
        sums = [probe.digest(f) + "  " + f.name for f in self.bundle.iterdir()
                if f.name != "SHA256SUMS"]
        (self.bundle / "SHA256SUMS").write_text("\n".join(sums) + "\n")
        for f in self.bundle.iterdir():
            f.chmod(0o444)
        self.bundle.chmod(0o555)

    def test_pinned_output(self):
        check = probe.validate_bundle
        self.assertEqual(check(self.bundle, "probe", self.source_sha)[0], self.meta)
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            check(self.bundle, "probe", "0" * 64)
        with self.assertRaisesRegex(ValueError, "selected Nix"):
            check(self.bundle, "cosmic", self.source_sha)
        for key, bad in (("system", "x86_64-linux"), ("drivers", []), ("root", "/dev/sda"),
                         ("init", "/bin/sh"), ("machine", "pc"), ("disk", "qcow2")):
            with self.subTest(key=key), mock.patch.dict(self.meta, {key: bad}):
                self.seal()
                with self.assertRaisesRegex(ValueError, "configuration mismatch"):
                    check(self.bundle, "probe", self.source_sha)

    def test_corrupt_or_removed(self):
        image = self.bundle / "Image"
        image.chmod(0o600)
        image.write_bytes(bytes(64))
        image.chmod(0o444)
        with self.assertRaisesRegex(ValueError, "bad hash"):
            probe.validate_bundle(self.bundle, "probe", self.source_sha)
        self.seal()
        with self.assertRaisesRegex(ValueError, "Linux ARM64"):
            probe.validate_bundle(self.bundle, "probe", self.source_sha)
        self.bundle.chmod(0o700)
        (self.bundle / "initrd").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            probe.validate_bundle(self.bundle, "probe", self.source_sha)

    def test_foreign_overlay(self):
        base = self.bundle / "root.raw"
        layer = self.root / "layer.qcow2"
        layer.touch()
        info = {"format": "qcow2", "backing-filename-format": "raw", "virtual-size": 2048,
                "backing-filename": str(base), "full-backing-filename": str(base)}
        with mock.patch.object(probe, "capture", return_value=json.dumps(info)) as qemu:
            self.assertEqual(probe.verify_overlay(layer, base), info)
            for key in ("full-backing-filename", "backing-filename-format", "virtual-size"):
                qemu.return_value = json.dumps({**info, key: "other"})
                with self.assertRaisesRegex(ValueError, "wrong backing"):
                    probe.verify_overlay(layer, base)

    def test_reopen_then_replace(self):
        probe.new_round(self.out)
        args = mock.Mock(out=self.out, profile="probe", bundle=self.bundle,
                         source_sha256=self.source_sha)
        seen = []

        def fake_launch(directory, record, guest):
            seen.append((guest["layer"], guest["previous"]))
            record["userspace"] = dict(nonce="token", boot_id=str(directory))

        def create(*args):
            Path(args[-1]).touch(exist_ok=False)

        result = {}
        with mock.patch.object(probe, "launch", fake_launch), mock.patch.object(
                probe, "capture", create), mock.patch.object(probe, "verify_overlay", return_value={}):
            probe.run(args, result)
        self.assertEqual([previous for _, previous in seen], ["empty", "token", "empty"])
        self.assertEqual(seen[0][0], seen[1][0])
        self.assertNotEqual(seen[0][0], seen[2][0])
        self.assertEqual(result["base_after"], result["hashes"]["root.raw"])
        self.assertEqual(result["desktop_interaction"], "unverified")
        self.assertEqual(result["counter"], "unverified")

    def test_old_serial_or_host(self):
        init = self.meta["init"]
        guest = dict(previous="empty", init=init)
        line = f"OS103 abc aarch64 {init[:-5]} empty 6.11 2209abcd-1234-1234-1234-000000000000\n"
        self.assertEqual(probe.witness(line, "abc", guest)["kernel"], "6.11")
        for bad in ("Weston Wayland", "COSMIC X11", line * 2, line.replace("abc ", "old "),
                    line.replace("aarch64", "x86_64"), line.replace("empty", "old")):
            with self.assertRaises(ValueError):
                probe.witness(bad, "abc", guest)


class MultiAppManifest(PrivateRound):
    def _write_elf(self, rel, machine=b"\xb7\x00"):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x7fELF\x02\x01" + bytes(12) + machine)
        return path, probe.digest(path)

    def _base_manifest(self, app_path, app_sha, sc_path, sc_sha, **overrides):
        data = {
            "schema": prepare.BUNDLE_MANIFEST_SCHEMA,
            "distro_commit": probe.DISTRO,
            "nixpkgs_lock_sha256": probe.LOCK,
            "build_host": {"machine": "aarch64"},
            "toolchain": {"target_triple": "aarch64-unknown-linux-gnu"},
            "artifacts": {
                "auto-term": {
                    "kind": "app",
                    "app_id": "auto-term",
                    "track": "a2r",
                    "build_kind": "spark-to-aunix-arm64-target",
                    "path": str(app_path),
                    "entry": "auto-term/bin/autonix-auto-term",
                    "arch": "aarch64",
                    "abi": "aarch64-unknown-linux-gnu",
                    "elf_sha256": app_sha,
                    "source_sha256": "a" * 64,
                    "expected_interp": "/nix/store/glibc/lib/ld-linux-aarch64.so.1",
                    "required_needed": ["libc.so.6"],
                    "wrap": True,
                    "sidecars": [{"entry": "auto-term/lib/libautoterm_core.so", "elf_sha256": sc_sha}],
                },
                "libautoterm_core": {
                    "kind": "sidecar",
                    "track": "sidecar",
                    "build_kind": "spark-to-aunix-arm64-target",
                    "path": str(sc_path),
                    "entry": "auto-term/lib/libautoterm_core.so",
                    "arch": "aarch64",
                    "abi": "aarch64-unknown-linux-gnu",
                    "elf_sha256": sc_sha,
                    "source_sha256": "a" * 64,
                    "required_needed": ["libc.so.6"],
                },
            },
        }
        data.update(overrides)
        mpath = self.root / "bundle-manifest.json"
        mpath.write_text(json.dumps(data))
        return mpath, data

    def test_valid_and_negative_controls(self):
        self.enterContext(mock.patch.object(prepare, "SCOPE", self.root))
        app_path, app_sha = self._write_elf("pkg/autonix-auto-term")
        sc_path, sc_sha = self._write_elf("pkg/libautoterm_core.so")
        mpath, data = self._base_manifest(app_path, app_sha, sc_path, sc_sha)
        readelf_ok = ("[Requesting program interpreter: /nix/store/glibc/lib/ld-linux-aarch64.so.1]\n"
                      " (NEEDED) Shared library: [libc.so.6]")
        with mock.patch.object(prepare, "capture", return_value=readelf_ok) as cap:
            files, meta = prepare.verified_app_bundle_manifest(mpath)
            self.assertIn("os111/raw/auto-term/bin/autonix-auto-term", files)
            self.assertIn("os111-manifest.json", files)
            self.assertEqual(meta["artifacts"]["auto-term"]["interp"],
                             "/nix/store/glibc/lib/ld-linux-aarch64.so.1")
            # Wrong lock
            mpath.write_text(json.dumps({**data, "nixpkgs_lock_sha256": "0" * 64}))
            with self.assertRaisesRegex(ValueError, "nixpkgs_lock_sha256"):
                prepare.verified_app_bundle_manifest(mpath)
            # Wrong arch (x86_64)
            bad_path, bad_sha = self._write_elf("pkg/bad-x64", machine=b"\x3e\x00")
            bad_data = json.loads(json.dumps(data))
            bad_data["artifacts"]["auto-term"]["path"] = str(bad_path)
            bad_data["artifacts"]["auto-term"]["elf_sha256"] = bad_sha
            mpath.write_text(json.dumps(bad_data))
            with self.assertRaisesRegex(ValueError, "wrong ELF architecture"):
                prepare.verified_app_bundle_manifest(mpath)
            # Tampered ELF digest
            tamper_data = json.loads(json.dumps(data))
            tamper_data["artifacts"]["auto-term"]["elf_sha256"] = "1" * 64
            mpath.write_text(json.dumps(tamper_data))
            with self.assertRaisesRegex(ValueError, "ELF digest mismatch"):
                prepare.verified_app_bundle_manifest(mpath)
            # Missing library
            cap.return_value = "[Requesting program interpreter: /nix/store/glibc/lib/ld-linux-aarch64.so.1]\n"
            mpath.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "missing library"):
                prepare.verified_app_bundle_manifest(mpath)
            # Missing sidecar
            cap.return_value = readelf_ok
            miss_sc = json.loads(json.dumps(data))
            del miss_sc["artifacts"]["libautoterm_core"]
            mpath.write_text(json.dumps(miss_sc))
            with self.assertRaisesRegex(ValueError, "missing or mismatched sidecar"):
                prepare.verified_app_bundle_manifest(mpath)
            # Cross-app receipt mismatch
            rel = self.root / "pkg/other.release.json"
            pm = self.root / "pkg/other.manifest.json"
            pm_obj = {"app_id": "os-config", "arch": "aarch64", "abi": "aarch64-unknown-linux-gnu",
                      "elf_sha256": app_sha, "source_sha256": "a" * 64}
            pm.write_text(json.dumps(pm_obj))
            rel.write_text(json.dumps({**pm_obj, "manifest_sha256": probe.digest(pm)}))
            cross = json.loads(json.dumps(data))
            cross["artifacts"]["auto-term"].update(
                release_path=str(rel), manifest_path=str(pm), release_sha256=probe.digest(rel)
            )
            mpath.write_text(json.dumps(cross))
            with self.assertRaisesRegex(ValueError, "receipt mismatch"):
                prepare.verified_app_bundle_manifest(mpath)


class ReconcileS5bK(unittest.TestCase):
    def _matrix(self):
        tools = {"auto-ui-tool": "1" * 64, "emit-aunix-a2r-app": "2" * 64}
        cells = []
        for app in reconcile.APPS:
            for mode in reconcile.MODES:
                cells.append({
                    "app_id": app,
                    "mode": mode,
                    "platform": "aunix-arm64-kvm",
                    "arch": "aarch64",
                    "session": "cosmic-wayland",
                    "status": "pass",
                    "evidence": {
                        "wayland_verified": True,
                        "guest_pid": 1234,
                        "elf_sha256": "a" * 64,
                        "business_summary": "verified inside COSMIC Wayland guest",
                    },
                })
        return {
            "schema": reconcile.SCHEMA,
            "platform": "aunix-arm64-kvm",
            "arch": "aarch64",
            "session": "cosmic-wayland",
            "accel": "kvm",
            "distro_commit": probe.DISTRO,
            "tool_sha256": tools,
            "cells": cells,
        }, tools

    def test_valid_and_rejections(self):
        mat, tools = self._matrix()
        self.assertEqual(reconcile.validate_matrix(mat, tools)["total_cells"], 20)
        # Tool digest tamper
        bad_tools = dict(tools, **{"auto-ui-tool": "9" * 64})
        with self.assertRaisesRegex(ValueError, "tool_sha256 mismatch"):
            reconcile.validate_matrix(mat, bad_tools)
        # Missing one cell
        missing = json.loads(json.dumps(mat))
        missing["cells"].pop()
        with self.assertRaisesRegex(ValueError, "missing cells"):
            reconcile.validate_matrix(missing, tools)
        # Substituting x86-64 receipt
        sub = json.loads(json.dumps(mat))
        sub["cells"][0]["arch"] = "x86_64"
        with self.assertRaisesRegex(ValueError, "substituted platform"):
            reconcile.validate_matrix(sub, tools)
        # Passing without Wayland proof
        nowl = json.loads(json.dumps(mat))
        nowl["cells"][0]["evidence"]["wayland_verified"] = False
        with self.assertRaisesRegex(ValueError, "Wayland proof"):
            reconcile.validate_matrix(nowl, tools)
        # Passing with X11 / SSH source_kind
        ssh = json.loads(json.dumps(mat))
        ssh["cells"][0]["evidence"]["source_kind"] = "ssh"
        with self.assertRaisesRegex(ValueError, "forbidden evidence"):
            reconcile.validate_matrix(ssh, tools)
        # Missing explicit platform/arch/session on pass must be rejected
        no_plat = json.loads(json.dumps(mat))
        del no_plat["cells"][0]["platform"]
        with self.assertRaisesRegex(ValueError, "substituted platform"):
            reconcile.validate_matrix(no_plat, tools)
        # Bundle manifest cross-check catches elf_sha256 and source_sha256 drift
        manifest = {"artifacts": {
            a: {"elf_sha256": "a" * 64, "source_sha256": "b" * 64, "kind": "app", "sidecars": []}
            for a in reconcile.APPS
        }}
        mat_src = json.loads(json.dumps(mat))
        for c in mat_src["cells"]:
            c["evidence"]["source_sha256"] = "b" * 64
        self.assertEqual(reconcile.validate_matrix(mat_src, tools, manifest)["total_cells"], 20)
        bad_src = json.loads(json.dumps(mat_src))
        bad_src["cells"][0]["evidence"]["source_sha256"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "source_sha256 mismatch"):
            reconcile.validate_matrix(bad_src, tools, manifest)
        bad_elf = json.loads(json.dumps(mat_src))
        bad_elf["cells"][0]["evidence"]["elf_sha256"] = "d" * 64
        with self.assertRaisesRegex(ValueError, "elf_sha256 mismatch"):
            reconcile.validate_matrix(bad_elf, tools, manifest)
        # Foreign evidence markers in free text
        bad_txt = json.loads(json.dumps(mat))
        bad_txt["cells"][0]["evidence"]["business_summary"] = "run under xvfb"
        with self.assertRaisesRegex(ValueError, "foreign evidence marker xvfb"):
            reconcile.validate_matrix(bad_txt, tools)


if __name__ == "__main__":
    unittest.main()
