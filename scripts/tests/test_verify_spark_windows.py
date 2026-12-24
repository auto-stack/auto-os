"""Exercise verify_spark_windows with a stand-in client: no display server, network or app build."""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import verify_spark_windows as spark

FAKE_APP = Path(__file__).resolve().parent / "fixtures" / "spark_fake_app.py"
COMMIT = "a" * 40
TOOLS = ("auto", "auto-ui-tool", "emit-aunix-a2r-app")


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())


class Cell(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / "run"
        self.tools = self.work / "tools"
        for name in TOOLS:
            write(self.tools / name, b"tool-" + name.encode())
        product = self.work / "sources" / "auto-launcher"
        write(product / "pac.at", 'name: "launcher"\n')
        write(self.work / "sources" / "SOURCES.json", spark.encode(
            {"auto-launcher": {"repo": "auto-launcher", "commit": COMMIT, "path": str(product)}}))
        self.sources = self.work / "sources"
        self.mode = "hold"
        self.originals = {}
        for name, value in (
            ("start_xvfb", lambda log: (":119", subprocess.Popen(["sleep", "30"]))),
            ("load_expectation", lambda tools, built: hashlib.sha256(
                Path(os.path.realpath(sys.executable)).read_bytes()).hexdigest()),
            ("client_command", self.client_command),
            ("windows", self.windows),
        ):
            self.originals[name] = getattr(spark, name, None)
            setattr(spark, name, value)
        self.addCleanup(self.restore)

    def patch(self, name, value):
        self.originals.setdefault(name, getattr(spark, name, None))
        setattr(spark, name, value)

    def restore(self):
        for name, value in self.originals.items():
            if value is None:
                delattr(spark, name)
            else:
                setattr(spark, name, value)

    def client_command(self, mode, tools, scene, sources, env, pkg=None, release=None):
        return [sys.executable, "-B", str(FAKE_APP), self.mode], self.work

    def windows(self, display):
        pid_file = self.work / "fake.pid"
        try:
            pid = int(pid_file.read_text())
            os.kill(pid, 0)
        except (OSError, ValueError):
            return []
        return [{"id": 2097154, "pid": pid, "name": "启动器", "width": 1280, "height": 800}]

    def cell(self, mode="av-independent", **options):
        return spark.execute(self.root, "028-launcher", mode, self.sources, self.tools, hold=0.3, **options)

    def test_pass_cell_keeps_business_unverified(self):
        receipt, _ = self.cell()
        self.assertEqual(receipt["outcome"], "pass")
        self.assertEqual(receipt["stages"], {"emit": "不适用", "compile": "不适用", "load": "pass", "launch": "pass",
                                             "window": "pass", "interact": "未验", "exit": "pass", "cleanup": "pass"})
        self.assertEqual(receipt["business"], {"status": "未验", "evidence": None})
        self.assertEqual(receipt["exit"]["kind"], "stopped")
        self.assertIn(receipt["exit"]["rc"], (0, -15))
        self.assertEqual(receipt["cleanup"]["leftover_pids"], [])
        self.assertIsNone(receipt["host"])
        spark.check_receipt(receipt)

    def test_first_frame_only_receipt_cannot_claim_business(self):
        receipt, cell = self.cell()
        forged = dict(receipt, business={"status": "已验", "evidence": None})
        with self.assertRaisesRegex(ValueError, "business"):
            spark.check_receipt(forged)
        forged = json.loads((cell / "receipt.json").read_bytes())
        forged["stages"] = dict(forged["stages"], interact="pass")
        with self.assertRaisesRegex(ValueError, "interact"):
            spark.check_receipt(forged)

    def test_tampered_version_is_rejected(self):
        receipt, cell = self.cell()
        forged = json.loads((cell / "receipt.json").read_bytes())
        forged["version"]["tools"]["auto"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "tampered"):
            spark.check_receipt(forged)
        forged["identity_sha256"] = spark.identity_digest(forged)
        forged["version"]["product"]["commit"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "tampered"):
            spark.check_receipt(forged)

    def test_duplicate_scene_is_rejected(self):
        self.cell()
        args = type("Args", (), {"root": self.root})()
        self.assertEqual(len(spark.check(args)), 1)
        original = next(self.root.glob("cell-*"))
        shutil.copytree(original, original.with_name(original.name + "-copy"))
        with self.assertRaisesRegex(ValueError, "duplicate cell"):
            spark.check(args)

    def test_zero_execution_is_rejected(self):
        receipt, cell = self.cell()
        forged = json.loads((cell / "receipt.json").read_bytes())
        forged["exit"]["elapsed_ms"] = 0
        with self.assertRaisesRegex(ValueError, "zero execution"):
            spark.check_receipt(forged)
        forged["exit"]["elapsed_ms"] = 5
        forged["load"]["owners"] = []
        with self.assertRaisesRegex(ValueError, "load"):
            spark.check_receipt(forged)
        empty = type("Args", (), {"root": self.work / "empty"})()
        with self.assertRaisesRegex(ValueError, "zero execution"):
            spark.check(empty)

    def test_exit_timeout_fails(self):
        receipt, _ = self.cell(timeout=0.05)
        self.assertEqual(receipt["exit"]["kind"], "timeout")
        self.assertEqual(receipt["outcome"], "fail")
        self.assertEqual(receipt["stages"]["exit"], "fail")
        spark.check_receipt(receipt)

    def test_leftover_private_listener_fails_cleanup(self):
        self.mode = "leak"
        receipt, _ = self.cell()
        self.assertEqual(receipt["outcome"], "fail")
        self.assertEqual(receipt["stages"]["cleanup"], "fail")
        self.assertTrue(receipt["cleanup"]["leftover_listeners"])
        for listener in receipt["cleanup"]["leftover_listeners"]:
            for pid in listener["pids"]:
                os.kill(pid, signal.SIGKILL)

    def test_reparented_child_is_reclaimed(self):
        # Before this rule an AV cell left one tool process under the user's desktop per run,
        # while the receipt reported a clean cleanup because the tree no longer held it.
        self.mode = "escape"
        receipt, cell = self.cell()
        escaped = int((self.work / "escaped.pid").read_text())
        self.assertEqual(receipt["outcome"], "pass")
        self.assertEqual(receipt["cleanup"]["leftover_pids"], [])
        self.assertGreaterEqual(receipt["cleanup"]["reclaimed"], 1)
        self.assertFalse(Path(f"/proc/{escaped}").exists())

    def test_rq_cell_needs_a_serving_adopted_host(self):
        self.mode = "adopted"
        owner = hashlib.sha256(Path(os.path.realpath(sys.executable)).read_bytes()).hexdigest()
        self.patch("owner_expectation", lambda tools, expected: owner)
        self.patch("start_rqhost", lambda env, tool, token, runtime, log: (
            subprocess.Popen(["sleep", "30"]), {"inode": "1", "path": "fake", "pids": [1]}))
        receipt, _ = self.cell("av-rq")
        self.assertEqual(receipt["outcome"], "pass")
        self.assertTrue(receipt["host"]["served"] and receipt["host"]["adopted"])
        self.patch("start_rqhost", None)
        self.root = self.work / "run-without-host"
        receipt, _ = self.cell("av-rq", serve=False)
        # The stand-in still prints "adopted"; a log line alone cannot replace a serving host.
        self.assertEqual(receipt["outcome"], "fail")
        self.assertFalse(receipt["host"]["served"])
        self.assertEqual(receipt["stages"]["launch"], "fail")
        with self.assertRaisesRegex(ValueError, "serving host|launch is recorded as pass"):
            spark.check_receipt(dict(receipt, host=dict(receipt["host"], adopted=True),
                                     stages=dict(receipt["stages"], launch="pass")))

    def test_listener_closed_by_its_owner_is_not_blamed_on_the_cell(self):
        self.patch("socket_owners", lambda inodes: {"1": [4242], "2": [777]})
        before = {"unix": {"1": "/run/other.sock"}, "tcp": {"2": ("0100007F", 8080)}}
        after = {"unix": {"1": "/run/other.sock"}, "tcp": {}}
        kept, closed = spark.listeners_kept(before, after, {111, 222})
        self.assertTrue(kept)
        self.assertEqual((closed[0]["kind"], closed[0]["holders"]), ("tcp", [777]))
        kept, closed = spark.listeners_kept(before, after, {777})
        self.assertFalse(kept)
        self.assertEqual(closed, [])

    def test_listener_holders_are_json_lists(self):
        # A receipt once failed to serialize because socket_owners handed back sets.
        before = spark.unrelated_listeners("os110-none", "/nonexistent")
        kept, closed = spark.listeners_kept(before, before, set())
        self.assertTrue(kept)
        self.assertEqual(json.dumps(closed), "[]")
        json.dumps(spark.socket_owners(set(before["tcp"]) | set(before["unix"])))

    def test_render_lists_every_mode_and_the_ledger_difference(self):
        self.cell()
        ledger = self.work / "ledger.json"
        write(ledger, spark.encode({"rows": [
            {"entry": "028-launcher", "backend": "av", "window": "independent", "scenario": "窗口启动与退出",
             "status": "已验", "adopted": COMMIT}]}))
        args = type("Args", (), {"root": self.root, "ledger": ledger})()
        text = "\n".join(spark.render(args))
        self.assertIn("| `028-launcher` | av-independent | `aaaaaaaaaaaa` |", text)
        self.assertEqual(text.split("## 与 OS-105")[0].count("| 未执行 |"), 19)
        self.assertIn("窗口启动与退出 · 已验 · `aaaaaaaaaaaa`", text)
        self.assertIn("| 未验 |", text)


class Prepare(unittest.TestCase):
    def test_prepare_exports_the_named_commit(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        work = Path(temp.name)
        repo = work / "auto-launcher"
        repo.mkdir()
        git = lambda *a: subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t",
                                         *a], check=True, capture_output=True)
        git("init", "-q")
        write(repo / "pac.at", 'name: "launcher"\n')
        git("add", ".")
        git("commit", "-qm", "one")
        write(repo / "pac.at", 'name: "launcher-two"\n')
        git("commit", "-qam", "two")
        head = git("rev-parse", "HEAD").stdout.decode().strip()
        out = work / "out"
        args = type("Args", (), {"out": out, "repo": [f"auto-launcher={repo}"], "at": {"auto-launcher": "HEAD"}})()
        spark.prepare(args)
        sources = spark.load_sources(out)
        self.assertEqual(sources["auto-launcher"]["commit"], head)
        self.assertEqual(source(sources), {"repo": "auto-launcher", "commit": head})
        self.assertIn("launcher-two", (out / "auto-launcher" / "pac.at").read_text())


class SidecarPackaging(unittest.TestCase):
    def setUp(self):
        self._t0 = time.monotonic()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.out = self.work / "out"
        self.sources_dir = self.work / "sources"
        self.term_dir = self.sources_dir / "auto-term"
        self.cfg_dir = self.sources_dir / "auto-os-config" / "auto"
        write(self.term_dir / "app" / "pac.at", 'name: "auto-term"\n')
        write(self.cfg_dir / "pac.at", 'name: "os-config"\n')
        self.sources = {
            "auto-term": {"repo": "auto-term", "commit": COMMIT, "path": str(self.term_dir)},
            "auto-os-config": {"repo": "auto-os-config", "commit": "b" * 40, "path": str(self.cfg_dir.parent)},
        }
        self.orig_run = spark.run
        self.orig_elf = spark.elf
        self.addCleanup(self.restore)

    def tearDown(self):
        elapsed = time.monotonic() - self._t0
        self.assertLessEqual(elapsed, 10.0, f"case exceeded 10s gate: {elapsed:.3f}s")

    def restore(self):
        spark.run = self.orig_run
        spark.elf = self.orig_elf

    def test_os_config_scene_declares_auto_term_sidecar(self):
        scene = spark.load_scene("os-config")
        sc = scene["a2r"]["sidecar_lib"]
        self.assertEqual(sc["source_repo"], "auto-term")
        self.assertEqual(sc["crate"], "autoterm-core")
        self.assertEqual(sc["install"], "lib/libautoterm_core.so")
        # Non-sidecar app control must not carry sidecar_lib
        notes = spark.load_scene("015-notes")
        self.assertNotIn("sidecar_lib", notes["a2r"])

    def test_cross_repo_sidecar_builds_from_explicit_source_repo(self):
        captured = {}
        sidecar = spark.load_scene("os-config")["a2r"]["sidecar_lib"]
        target_so = self.out / "work" / "target-autoterm-core" / "debug" / "libautoterm_core.so"

        def fake_run(argv, cwd=None, env=None, full=False):
            captured["argv"] = argv
            captured["cwd"] = Path(cwd)
            write(target_so, b"\x7fELF-fake-aarch64-so")
            return {"argv": argv, "rc": 0, "elapsed_ms": 1, "stdout_tail": "", "stderr_tail": ""}

        spark.run = fake_run
        spark.elf = lambda path: {"machine": spark.AArch64}
        args = type("Args", (), {"sources": self.sources_dir, "out": self.out})()
        meta, image = spark.build_sidecar_lib(args, spark.load_scene("os-config"), sidecar, self.sources)
        self.assertEqual(captured["cwd"].resolve(), self.term_dir.resolve())
        self.assertEqual(meta["source_repo"], "auto-term")
        self.assertEqual(meta["source_commit"], COMMIT)
        self.assertEqual(image, target_so)
        self.assertEqual(meta["sha256"], hashlib.sha256(b"\x7fELF-fake-aarch64-so").hexdigest())

    def test_sidecar_rejects_missing_source_repo_and_wrong_arch(self):
        sidecar = spark.load_scene("os-config")["a2r"]["sidecar_lib"]
        args = type("Args", (), {"sources": self.sources_dir, "out": self.out})()
        only_cfg = {"auto-os-config": self.sources["auto-os-config"]}
        with self.assertRaisesRegex(ValueError, "source auto-term is not exported"):
            spark.build_sidecar_lib(args, spark.load_scene("os-config"), sidecar, only_cfg)

        target_so = self.out / "work" / "target-autoterm-core" / "debug" / "libautoterm_core.so"
        spark.run = lambda argv, cwd=None, env=None, full=False: (
            write(target_so, b"\x7fELF-fake-x86"),
            {"argv": argv, "rc": 0, "elapsed_ms": 1, "stdout_tail": "", "stderr_tail": ""},
        )[1]
        spark.elf = lambda path: {"machine": 62}  # EM_X86_64
        with self.assertRaisesRegex(ValueError, "not an aarch64 ELF"):
            spark.build_sidecar_lib(args, spark.load_scene("os-config"), sidecar, self.sources)

    def test_load_package_rejects_tampered_sidecar(self):
        pkg_dir = self.out / "os-config" / "pkg"
        lib = pkg_dir / "lib" / "libautoterm_core.so"
        rel = self.out / "os-config.release.json"
        write(lib, b"good-lib")
        write(rel, b'{"ok":true}')
        identity = {"repo": "auto-os-config", "commit": "b" * 40}
        rec = {
            "format": "auto-os/spark-a2r-package/1",
            "entry": "os-config",
            "product": identity,
            "release": str(rel),
            "release_sha256": hashlib.sha256(b'{"ok":true}').hexdigest(),
            "pkg": str(pkg_dir),
            "sidecar": {"install": "lib/libautoterm_core.so", "sha256": hashlib.sha256(b"good-lib").hexdigest()},
        }
        write(self.out / "os-config" / "build.json", spark.encode(rec))
        self.assertEqual(spark.load_package(self.out, "os-config", identity)["entry"], "os-config")
        write(lib, b"tampered-lib")
        with self.assertRaisesRegex(ValueError, "sidecar library changed after sealing"):
            spark.load_package(self.out, "os-config", identity)


def source(sources):
    return spark.source_identity(sources, "auto-launcher")


if __name__ == "__main__":
    unittest.main()
