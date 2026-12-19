"""OS-100 H2 controls. No builds, GUI, system installation or fixture downloads."""

from concurrent.futures import ThreadPoolExecutor
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import m35_release_candidate as h2
import prepare_m35_release as producer


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class Candidate(unittest.TestCase):
    """Small, non-executable stand-ins exercise the handoff, never B05 admission."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.pair = Path(scratch.name)
        self.index = self.pair / "h2.json"
        self.current = self.pair / "current.json"
        self.doc = {"schema": h2.SCHEMA, "generations": {}, "pins": {"sources": {}}}
        for gen in "AB":
            sources = {"notes": "real-notes", "counter": f"plus-{gen}"}
            self.doc["pins"]["sources"][gen] = sources
            hashes = {}
            for name in h2.payload():
                file = self.pair / gen / name
                write(file, (name + (gen if "counter" in name else "")).encode())
                if name in h2.binaries():
                    file.chmod(0o755)
                hashes[name] = h2.digest(file)
            self.doc["generations"][gen] = dict(
                batch_id="x4-" + gen, files=hashes, entries=h2.expectations(gen),
                apps={app: dict(source_sha256=value) for app, value in sources.items()})
        self.seal = self.save()

    def save(self):
        self.index.write_text(json.dumps(self.doc))
        return h2.digest(self.index)

    def test_external_digest_and_duplicate_fields(self):
        self.index.write_bytes(b'{"schema":"other",' + self.index.read_bytes()[1:])
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            h2.check(self.pair, self.seal, "A")
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            h2.check(self.pair, h2.digest(self.index), "A")

    def test_matrix_and_distinct_versions(self):
        for gen in "AB":
            row = h2.check(self.pair, self.seal, gen)
            self.assertEqual(len(row["entries"]), 8)
            self.assertEqual(row["entries"][0]["expected"]["start_plus_up"],
                             [0, 1, 2] if gen == "A" else [0, 2, 3])
        a, b = self.doc["generations"].values()
        before = b["entries"][-1]
        b["entries"][-1] = b["entries"][0]
        with self.assertRaisesRegex(ValueError, "matrix"):
            h2.check(self.pair, self.save(), "B")
        b["entries"][-1] = before
        b["files"] = a["files"]
        with self.assertRaisesRegex(ValueError, "identical Counter ELF"):
            h2.check(self.pair, self.save(), "B")

    def test_reject_partial_or_mixed_generations(self):
        for file in sorted(h2.payload()):
            path = self.pair / "B" / file
            data = path.read_bytes()
            path.unlink()
            with self.subTest(file=file), self.assertRaisesRegex(ValueError, "file set"):
                h2.check(self.pair, self.seal, "B")
            path.write_bytes(data)
            if file in h2.binaries():
                path.chmod(0o755)
        rel = h2.release("counter")
        shutil.copyfile(self.pair / "A" / rel, self.pair / "B" / rel)
        with self.assertRaisesRegex(ValueError, "digest mismatch.*counter.release"):
            h2.check(self.pair, self.seal, "B")

    def test_switch_preserves_a_on_damage_or_failed_replace(self):
        def activate(gen):
            h2.select(self.pair, self.seal, gen)
            self.assertEqual(h2.selected(self.pair, self.seal), gen)

        activate("A")
        previous = self.current.read_bytes()
        binary = self.pair / "B" / h2.DESKTOP
        original = binary.read_bytes()
        binary.write_bytes(original[:-1])
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            activate("B")
        binary.write_bytes(original)
        self.assertEqual(self.current.read_bytes(), previous)
        self.assertEqual(h2.selected(self.pair, self.seal), "A")
        with patch.object(h2.os, "replace", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                activate("B")
        self.assertEqual(self.current.read_bytes(), previous)
        self.assertEqual(h2.selected(self.pair, self.seal), "A")
        self.assertEqual({f.name for f in self.pair.iterdir()}, {"A", "B", "h2.json", "current.json"})
        activate("B")
        activate("A")
        self.assertEqual(self.current.read_bytes(), previous)


class Producer(unittest.TestCase):
    def test_required_components_and_independent_source(self):
        repos = {"auto-ui": {"cargo_lock_sha256": "ui-lock"}}
        pins = dict(inputs={"A": "input-A"}, repos=repos, sdk_manifest_sha256="sdk",
                    sources={"A": {"counter": "plus-one", "notes": "pinned-product"}},
                    host_tool_sha256="host")
        components = {k: dict(required=True, status="ok", kind=k, manifest_rel=f"tools/{k}/manifest.json")
                      for k in h2.TOOLS}
        for k in h2.APPS:
            components[k] = dict(
                required=True, status="ok", kind="a2r-app", app_id=k,
                emitter=producer.EMITTERS[k], source_sha256=pins["sources"]["A"][k],
                manifest_rel=f"apps/{k}/{k}/package-manifest.json",
                release_rel=f"apps/{k}/{k}.release.json", host_tool_sha256="host",
                lockfile_audit=dict(workspace_lock_sha256="ui-lock", added_packages=(
                    ["a2r_biz", "autonix-counter"] if k == "counter" else ["autonix-notes"])))
        batch = dict(schema="auto.aunix-batch-manifest/1", inputs_sha256="input-A",
                     sdk_manifest_sha256="sdk", repos=repos, components=components)
        self.assertEqual(producer.batch_metadata(batch, pins, "A"), components)
        for key in components:
            broken = copy.deepcopy(batch)
            del broken["components"][key]
            with self.assertRaisesRegex(ValueError, "incomplete X4"):
                producer.batch_metadata(broken, pins, "A")
        for key, field, bad, error in [
            ("notes", "required", False, "not required"),
            ("notes", "source_sha256", "015-demo", "unexpected source"),
            ("notes", "release_rel", "../A/notes.release.json", "package path"),
            ("counter", "app_id", "service-counter", "wrong app"),
            ("counter", "host_tool_sha256", "host-2", "host tool"),
            ("tools-checked-av", "status", "failed", "not required"),
        ]:
            broken = copy.deepcopy(batch)
            broken["components"][key][field] = bad
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                producer.batch_metadata(broken, pins, "A")


@unittest.skipUnless(os.environ.get("AUTO_OS_H2_PAIR"), "prepare H2 pair for real B05 integration")
class InstalledInputs(unittest.TestCase):
    def setUp(self):
        self.pair = Path(os.environ["AUTO_OS_H2_PAIR"])
        self.sha = os.environ["AUTO_OS_H2_SHA256"]
        self.launcher = Path(os.environ["AUTO_OS_H2_LAUNCHER"]).resolve(strict=True)
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_real_notes_menu_release_and_elf(self):
        h2.check(self.pair, self.sha, "A")
        name = "notes"
        package = self.root / h2.package(name)
        release = self.root / h2.release(name)
        shutil.copytree(self.pair / "A" / h2.package(name), package)
        write(release, (self.pair / "A" / h2.release(name)).read_bytes())
        def positive(mode):
            result = subprocess.run([self.launcher, *h2.launch_args(self.root, name, mode),
                                     "--verify-only"], timeout=6, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"app_id=notes render_mode={mode} target={package}", result.stderr)

        positive("rq")

        def reject(file, data, stage, root=self.root):
            original = file.read_bytes()
            self.assertNotEqual(original, data)
            file.write_bytes(data)
            try:
                result = subprocess.run([self.launcher, *h2.launch_args(root, name, "rq"),
                                         "--verify-only"], timeout=5, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(stage, result.stderr)
                self.assertNotIn("[auto-os-launch]", result.stderr)
            finally:
                file.write_bytes(original)

        # Both menu and ELF faults must traverse the real, full ELF hash.
        # Keep separate package roots so the independent controls cannot mask one another.
        other = self.root / "elf-case"
        other_pkg = other / h2.package(name)
        shutil.copytree(package, other_pkg)
        write(other / h2.release(name), release.read_bytes())
        binary = other_pkg / "bin/autonix-notes"
        elf = binary.read_bytes()
        reject(binary, elf[:18] + b"\xb7\x00" + elf[20:], "machine=0x00b7", other)
        with ThreadPoolExecutor(max_workers=1) as pool:
            changed = elf[:-1] + bytes([elf[-1] ^ 1])
            check_elf = pool.submit(reject, binary, changed, "elf_sha256 mismatch", other)
            menu = package / "share/applications/autonix-notes.desktop"
            reject(menu, menu.read_bytes().replace(b"Exec=autonix-notes", b"Exec=ui-desktop"),
                   "linux_pkg.desktop")
            reject(release, (self.pair / "A" / h2.release("counter")).read_bytes(), "no release identity")
            reject(release, b'{"app_id":"notes",' + release.read_bytes()[1:], "duplicate field")
            check_elf.result()
        self.assertEqual(h2.digest(binary), h2.digest(package / "bin/autonix-notes"))
        positive("independent")

    def test_real_counter_cross_generation_release_and_installed_menu(self):
        h2.check(self.pair, self.sha, "B")
        root = self.pair / "B"
        argv = h2.launch_args(root, "counter", "independent")
        argv[-1] = str(self.pair / "A" / h2.release("counter"))
        result = subprocess.run([self.launcher, *argv, "--verify-only"],
                                capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("source_sha256 mismatch", result.stderr)
        path = self.root / "autonix-counter-independent.desktop"
        command = " ".join([str(root / h2.DESKTOP), *h2.launch_args(root, "counter", "independent")])
        installed = (f"[Desktop Entry]\nType=Application\nName=counter\nExec={command}\n"
                     "X-AutoOS-AppId=counter\nX-AutoOS-Engine=a2r\nX-AutoOS-RenderMode=independent\n")
        path.write_text(installed)
        h2.preflight(root, self.launcher, "counter", "independent", self.root)
        path.write_text(installed.replace(str(root), str(self.pair / "A")))
        with self.assertRaisesRegex(ValueError, "installed Exec mismatch"):
            h2.preflight(root, self.launcher, "counter", "independent", self.root)
