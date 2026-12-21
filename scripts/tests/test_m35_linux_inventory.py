"""Exercise the public inventory against isolated Git trees, without network or app builds."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import m35_linux_inventory as inventory

SOURCE = SCRIPTS.parent


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), "-c", "user.name=fixture", "-c", "user.email=test@example.org",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull, *args],
        stderr=subprocess.PIPE,
    ).decode().strip()


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())


def commit(root, *paths):
    if paths:
        git(root, "add", "--", *paths)
    git(root, "commit", "-qm", "fixture")
    return git(root, "rev-parse", "HEAD")


def app(path, owner, nested=""):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q")
    git(path, "remote", "add", "origin", f"https://github.com/auto-stack/{owner}.git")
    write(path / nested / "pac.at", 'name: "example"\n')
    write(path / nested / "src/front/app.at", "app {}\n")
    return commit(path, ".")


class Inventory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.root = self.work / "auto-os"
        self.root.mkdir()
        git(self.root, "init", "-q")
        for name in (inventory.MANIFEST, inventory.MODULES, inventory.IMPORTS,
                     inventory.CLONES, inventory.WIN_AUDIT, *inventory.SHARED,
                     "apps/auto-syslog/pac.at", "apps/auto-syslog/src/front/app.at"):
            write(self.root / name, (SOURCE / name).read_bytes())
        self.manifest = self.root / inventory.MANIFEST
        self.apps = json.loads(self.manifest.read_bytes())["apps"]
        original = commit(self.root, ".")
        c01 = (SOURCE / inventory.C01).read_text(encoding="utf-8")
        self.c01 = self.root / inventory.C01
        write(self.c01, c01.replace("939037aa3cd9407f1c7229add33f33e62de7f7b8", original))
        for row in git(SOURCE, "ls-tree", "HEAD", "apps/").splitlines():
            if row.startswith("160000"):
                _, _, sha, path = row.split()
                self.pin(path, sha)
        commit(self.root, inventory.C01)

    def pin(self, path, sha):
        git(self.root, "update-index", "--add", "--cacheinfo", f"160000,{sha},{path}")

    def build(self):
        return inventory.build(self.root, git(self.root, "rev-parse", "HEAD"))

    def cli(self, *args, ok=True):
        proc = subprocess.run([sys.executable, "-B", str(SCRIPTS / "m35_linux_inventory.py"), *args],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
        return proc.stdout if ok else proc.stderr

    def test_scope_products_launch_and_history(self):
        data = self.build()
        self.assertEqual(data["counts"], {"entries": 29, "products": 28, "launch": 5,
                                         "sources": {"已核入口": 1, "未检出": 28}})
        self.assertEqual(data["products"]["AutoJade"], ["jade-edit", "jade-garden"])
        self.assertEqual(data["baseline"]["launch"],
                         ["015-notes", "027-file-manager", "028-launcher", "auto-term", "os-config"])
        rows = data["entries"]
        self.assertEqual(rows["039-syslog"]["owner"], "auto-os")
        self.assertEqual(rows["015-notes"]["repo"], "apps/auto-notes")
        self.assertEqual(rows["auto-scape"]["launch"], "native")
        self.assertEqual(rows["jade-edit"]["c01"], "C08")
        self.assertEqual(rows["020-music-player"]["c01"], "C10")
        self.assertEqual(data["discovery"]["import_only"], ["auto-kanban"])
        self.assertEqual(data["discovery"]["ecosystem_candidates"], ["auto-edit", "auto-shell"])
        self.assertNotIn("counter", rows)
        windows = rows["011-calculator"]["evidence"]["windows_native"]
        self.assertEqual(windows["history"]["result"], "通过")
        self.assertEqual(windows["stages"]["launch"], "未验")
        self.assertEqual(rows["011-calculator"]["evidence"]["spark_native"]["stages"]["launch"], "未验")
        self.assertNotIn("credential", inventory.encode(data).decode())
        self.assertEqual({i for items in data["products"].values() for i in items}, set(rows))

    def test_frozen_sources_and_same_count_substitutions(self):
        write(self.manifest, inventory.encode({"apps": self.apps[:-1] + [self.apps[0]]}))
        with self.assertRaisesRegex(ValueError, "unfrozen"):
            self.build()
        commit(self.root, inventory.MANIFEST)
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            self.build()
        self.apps[-1]["id"] = "counter"
        write(self.manifest, inventory.encode({"apps": self.apps}))
        commit(self.root, inventory.MANIFEST)
        with self.assertRaisesRegex(ValueError, r"removed=.*os-config.*added=.*counter"):
            self.build()

    def test_unapproved_paths_and_unknown_alias(self):
        for path in ("../rogue", "apps/auto-notes/../../private", "C:/private", "/tmp", "..\\rogue"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "unapproved root"):
                inventory.parse_manifest(inventory.encode({"apps": [dict(self.apps[0], repo=path)]}))
        self.apps[1]["repo"] = "apps/auto-term-extra/app"
        write(self.manifest, inventory.encode({"apps": self.apps}))
        commit(self.root, inventory.MANIFEST)
        with self.assertRaisesRegex(ValueError, "unreviewed C01 change"):
            self.build()
        with self.assertRaisesRegex(ValueError, "missing gitlink"):
            inventory.sources(self.root, "HEAD", self.apps[1], {"apps/auto-term": "0" * 40})

    def test_nested_and_conflicting_physical_sources(self):
        term = self.root / "apps/auto-term"
        version = app(term, "auto-term", "app")
        self.assertEqual(self.build()["entries"]["auto-term"]["source"]["state"], "错 pin")
        self.pin("apps/auto-term", version)
        commit(self.root)
        info = self.build()["entries"]["auto-term"]["source"]
        self.assertEqual(info["container"]["entry"], "src/front/app.at")
        self.assertEqual(info["route"], "登记")
        self.assertEqual(info["state"], "已核入口")
        sibling = self.work / "auto-term"
        app(sibling, "auto-term", "app")
        write(sibling / "app/pac.at", 'name: "changed"\n')
        commit(sibling, "app/pac.at")
        self.assertEqual(self.build()["entries"]["auto-term"]["source"]["state"], "来源冲突")
        git(sibling, "remote", "set-url", "origin", "https://example.org/wrong.git")
        with self.assertRaisesRegex(ValueError, "wrong repository"):
            self.build()

    def test_external_partial_alias_and_discovery(self):
        app(self.work / "auto-down", "auto-down", "jade-garden/front/ace")
        write(self.root / "apps/unknown/pac.at", "name: 'unknown'")
        data = self.build()
        self.assertEqual(data["discovery"]["unregistered"], ["unknown"])
        self.assertEqual(data["counts"]["products"], 28)
        self.assertEqual(data["entries"]["jade-edit"]["source"]["state"], "未检出")
        self.assertEqual(data["entries"]["jade-garden"]["source"]["state"], "已核入口")
        self.assertTrue(all(state == "未验" for key in data["products"]["AutoJade"]
                            for row in data["entries"][key]["evidence"].values()
                            for state in row["stages"].values()))

    def test_missing_version_paused_and_untrusted_history(self):
        write(self.root / "apps/auto-calc/pac.at", "name: ghost")
        self.assertEqual(self.build()["entries"]["011-calculator"]["source"]["state"], "未核仓根")
        self.apps[0]["status"] = "paused"
        write(self.manifest, inventory.encode({"apps": self.apps}))
        commit(self.root, inventory.MANIFEST)
        paused = self.build()["entries"]["auto-musk"]
        self.assertEqual(paused["next_step"], "核暂停原因")
        history = self.root / inventory.WIN_AUDIT
        write(history, history.read_text().replace("`685888623f67`", "`000000000000`"))
        commit(self.root, inventory.WIN_AUDIT)
        with self.assertRaisesRegex(ValueError, "inconsistent OS-095 revision"):
            self.build()

    def test_rebuild_relocate_and_diff(self):
        one, two = self.work / "first", self.work / "second"
        self.cli("build", "--root", self.root, "--out", one)
        self.root = self.root.rename(self.work / "renamed")
        self.cli("build", "--root", self.root, "--snapshot", one / "snapshot.json", "--out", two)
        for path in one.iterdir():
            self.assertEqual(path.read_bytes(), (two / path.name).read_bytes())
        self.assertEqual(json.loads(self.cli("diff", "--before", one, "--after", two))["recheck"], [])
        self.pin("apps/auto-calc", "1" * 40)
        commit(self.root)
        self.assertIn("differs from HEAD", self.cli("verify", "--input", one, "--root", self.root, ok=False))
        three = self.work / "new-pin"
        self.cli("build", "--root", self.root, "--out", three)
        diff = json.loads(self.cli("diff", "--before", one, "--after", three))
        self.assertEqual(diff["recheck"], ["011-calculator"])
        change = diff["changed_entries"]["011-calculator"]
        self.assertEqual(change["new"]["pin"], "1" * 40)
        self.assertIn("source", change["fields"])
        write(self.root / inventory.SHARED[0], "changed")
        commit(self.root, inventory.SHARED[0])
        diff = inventory.compare(json.loads((three / "inventory.json").read_bytes()), self.build())
        self.assertEqual(diff["shared_changes"], [inventory.SHARED[0]])
        self.assertEqual(len(diff["recheck"]), 29)

    def test_evidence_forgery_and_missing_fields(self):
        dest = self.work / "verified"
        self.cli("build", "--root", self.root, "--out", dest)
        args = ("verify", "--root", self.root, "--input", dest)
        self.cli(*args)
        path = dest / "inventory.json"
        original = path.read_bytes()
        for name in ("owner", "evidence", "recheck", "build-as-action", "windows_native",
                     "spark_weston", "arm_guest", "aunix_ssh", "H3", "unapproved-alias"):
            with self.subTest(mutation=name):
                data = json.loads(original)
                row = data["entries"]["015-notes"]
                records = row["evidence"]
                if name in ("owner", "evidence"):
                    del row[name]
                elif name == "recheck":
                    del records["aunix_wayland"]["recheck"]
                elif name == "H3":
                    records["aunix_wayland"].update(proof="H3", stages={"install": "已验"})
                elif name == "unapproved-alias":
                    data["products"]["AutoJade"].append("015-notes")
                elif name == "build-as-action":
                    records["spark_native"].update(proof="compiled", stages={"interact": "已验"})
                else:
                    records["aunix_wayland"] = dict(records[name], stages={"interact": "已验"})
                write(path, inventory.encode(data))
                self.assertIn("reconstruction mismatch", self.cli(*args, ok=False))
        write(path, original)
        self.cli(*args)
        write(dest / "m35-linux-product-inventory.md", "ok")
        self.assertIn("reconstruction mismatch", self.cli(*args, ok=False))

    def test_unreviewed_scope_and_missing_module(self):
        write(self.c01, self.c01.read_text().replace("`apps/auto-notes`", "`examples/ui/015-notes`"))
        commit(self.root, inventory.C01)
        with self.assertRaisesRegex(ValueError, "C01 mismatch"):
            self.build()
        git(self.root, "update-index", "--force-remove", "apps/auto-get")
        commit(self.root)
        with self.assertRaisesRegex(ValueError, "gitlink mismatch"):
            self.build()


if __name__ == "__main__":
    unittest.main()
