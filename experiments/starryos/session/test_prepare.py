#!/usr/bin/env python3
"""Small V-01 controls. Pass the D06 pack directory, set TMPDIR to private scratch."""

from pathlib import Path
import sys
import tempfile
import time
import unittest

import prepare


class Admission(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="k03-test-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.out = self.root / "out"
        self.pack = self.root / "pack"
        self.stage = self.pack / "stage"
        self.stage.mkdir(parents=True)

    def test_existing_output(self):
        self.out.mkdir()
        marker = self.out / "sentinel"
        marker.write_bytes(b"prior")
        with self.assertRaisesRegex(ValueError, "output already exists"):
            prepare.prepare(self.pack, self.out)
        self.assertEqual(marker.read_bytes(), b"prior")

    def test_inside_pack(self):
        with self.assertRaisesRegex(ValueError, "inside frozen pack"):
            prepare.prepare(self.pack, self.pack / "new")
        self.assertFalse((self.pack / "new").exists())

    def test_truncated_archive(self):
        (self.pack / self.freeze["pack"]["file"]).write_bytes(b"truncated")
        with self.assertRaisesRegex(ValueError, "pack archive size mismatch"):
            prepare.prepare(self.pack, self.out)
        self.assertFalse(self.out.exists())

    def test_wrong_index(self):
        (self.stage / "d06.json").write_bytes(self.raw_index + b" ")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            prepare.publish(self.stage, self.out, self.freeze)
        self.assertFalse(self.out.exists())

    def test_incomplete_transfer(self):
        # Keep the true sealed index and exact names. The on-disk payload is
        # incomplete. The verifier must reject it *after* the private copy.
        (self.stage / "d06.json").write_bytes(self.raw_index)
        for key in self.index["files"]:
            path = self.stage / key
            path.parent.mkdir(exist_ok=True, parents=True)
            path.touch()
        with self.assertRaisesRegex(ValueError, "stage size mismatch"):
            prepare.publish(self.stage, self.out, self.freeze)
        self.assertEqual(list(self.root.iterdir()), [self.pack])

    def test_changed_template(self):
        menu = dict(self.index["menus"][0], sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "menu template mismatch"):
            prepare.render(menu)

    def catalog(self):
        directory = self.root / "applications"
        directory.mkdir()
        for menu in self.index["menus"]:
            (directory / menu["file"]).write_bytes(prepare.render(menu))
        self.assertEqual(len(list(directory.iterdir())), 12)
        return directory

    def test_menu_matrix(self):
        catalog = prepare.check_catalog(self.catalog())
        self.assertEqual(set(catalog), {"config", "counter", "explorer", "launcher", "notes", "term"})
        for app, argv in catalog.items():
            self.assertEqual(argv, [
                "/run/current-system/sw/bin/ui-desktop", "--launch-installed", app,
                "--render-mode", "independent", "--packages-root",
                "/run/current-system/sw/share/autoos/packages", "--release-manifest",
                f"/run/current-system/sw/share/autoos/releases/{app}.release.json",
            ])

    def test_wrong_app_id(self):
        directory = self.catalog()
        path = directory / "autonix-notes-independent.desktop"
        path.write_bytes(path.read_bytes().replace(b"AppId=notes", b"AppId=term"))
        with self.assertRaisesRegex(ValueError, "wrong Launcher identity"):
            prepare.check_catalog(directory)

    def test_wrong_release(self):
        directory = self.catalog()
        path = directory / "autonix-explorer-independent.desktop"
        path.write_bytes(path.read_bytes().replace(b"explorer.release", b"launcher.release"))
        with self.assertRaisesRegex(ValueError, "wrong Launcher command"):
            prepare.check_catalog(directory)

    def test_rq_only(self):
        directory = self.catalog()
        (directory / "autonix-notes-independent.desktop").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete Launcher catalog"):
            prepare.check_catalog(directory)


class TimedResult(unittest.TextTestResult):
    def startTest(self, test):
        self.started = time.perf_counter_ns()
        super().startTest(test)

    def stopTest(self, test):
        elapsed = time.perf_counter_ns() - self.started
        self.stream.writeln(f"{test.id()} {elapsed / 1e9:.9f}s")
        if elapsed > 10_000_000_000:
            self.addFailure(test, (AssertionError, AssertionError("case exceeded 10 s"), None))
        super().stopTest(test)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: test_prepare.py D06_PACK_DIRECTORY")
    index = Path(sys.argv[1]) / "stage/d06.json"
    Admission.freeze = prepare.d06.read_json(prepare.FREEZE)
    Admission.index = prepare.d06.read_json(index, Admission.freeze["index"]["sha256"])
    Admission.raw_index = index.read_bytes()
    unittest.main(argv=[sys.argv[0]], testRunner=unittest.TextTestRunner(
        resultclass=TimedResult, verbosity=0,
    ))
