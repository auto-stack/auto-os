"""Check the S5b Spark ledger rules on a synthetic inventory, without Git or app builds."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import m35_spark_ledger as ledger

LAUNCH = ["015-notes", "027-file-manager", "auto-term", "028-launcher", "os-config"]
LATER = ["jade-edit", "jade-garden", "013-todo", "020-music-player", "011-calculator", "auto-get",
         "039-syslog", "auto-scape", "auto-musk"]
TOOLS = ("011-calculator", "auto-get", "039-syslog")
NOPIN = ("auto-musk", "jade-edit", "039-syslog")
FULL = "a" * 40


def batch_of(key):
    return "首发" if key in LAUNCH else ("工具" if key in TOOLS else "编辑阅读")


def inventory():
    entries = {}
    for key in LAUNCH + LATER:
        entries[key] = {"id": key, "product_id": "AutoJade" if key.startswith("jade") else key,
                        "batch": batch_of(key), "launch": "native" if key == "auto-scape" else "ace",
                        "check": "样例场景", "source": {} if key in NOPIN else {"pin": FULL}}
    return {"inputs": {"os_revision": "c" * 40}, "entries": entries,
            "products": {"AutoJade": ["jade-edit", "jade-garden"]}}


def row(key, backend, window, **override):
    base = {"entry": key, "product": "AutoJade" if key.startswith("jade") else key, "batch": batch_of(key),
            "backend": backend, "window": window, "host": "Spark", "adopted": FULL,
            "scenario": "样例场景", "status": "未验",
            "stages": {stage: "未验" for stage in ledger.STAGES}, "evidence": "", "reason": "未执行",
            "recheck": "工具链或源码变化", "pin": None if key in NOPIN else FULL, "basis": ""}
    base.update(override)
    return base


def passing(base, **override):
    base.update(status="已验", stages={stage: "已验" for stage in ledger.STAGES}, evidence="ref:sha", reason="")
    base.update(override)
    return base


def grid_of(item):
    return item["entry"], item["backend"], item["window"]


class Ledger(unittest.TestCase):
    def setUp(self):
        self.inv = inventory()
        self.rows = []
        for key in LAUNCH + LATER:
            windows = ledger.GRID if key != "auto-scape" else (("native", "none"),)
            self.rows += [row(key, backend, window) for backend, window in windows]
        self.doc = {"format": ledger.FORMAT, **ledger.HOST, "os_revision": "c" * 40,
                    "inventory_binding": ledger.binding(self.inv), "rows": self.rows, "clone_heads": {},
                    "deltas": [], "batches": {name: "open" for name in ("首发", "编辑阅读", "工具")}}

    def check(self):
        return ledger.check(self.doc, self.inv)

    def replace(self, target, **override):
        index = next(i for i, r in enumerate(self.rows) if grid_of(r) == target)
        self.rows[index] = dict(self.rows[index], **override)
        return self.rows[index]

    def test_counts_entries_products_launch_and_jade(self):
        counts = self.check()
        self.assertEqual((counts["entries"], counts["products"], counts["rows"], counts["grids"]), (14, 13, 53, 53))
        self.assertEqual((counts["launch"], counts["later"]), (sorted(LAUNCH), 9))
        self.assertEqual((counts["jade"], counts["source_deltas"]), (["jade-edit", "jade-garden"], []))
        self.assertEqual(counts["status"], {"未验": 53})
        self.rows.append(row("jade-garden", "av", "independent", scenario="独立窗启动与退出"))
        self.assertEqual(self.check()["rows"], 54)
        self.replace(("jade-garden", "av", "independent"), scenario="其他场景")
        with self.assertRaisesRegex(ValueError, "lacks the registered scenario"):
            self.check()

    def test_missing_grid_and_double_count_are_rejected(self):
        self.rows[:] = [r for r in self.rows if grid_of(r) != ("auto-musk", "a2r", "rq")]
        with self.assertRaisesRegex(ValueError, "missing grid a2r/rq for auto-musk"):
            self.check()
        self.setUp()
        self.rows.append(dict(self.rows[0]))
        with self.assertRaisesRegex(ValueError, "duplicate row"):
            self.check()
        self.setUp()
        self.doc["clone_heads"]["counter"] = FULL
        with self.assertRaisesRegex(ValueError, "unknown entry"):
            self.check()
        self.rows[0]["host"] = "Windows"
        with self.assertRaisesRegex(ValueError, "bad host"):
            self.check()

    def test_forged_pass_and_unfounded_not_applicable_are_rejected(self):
        target = ("011-calculator", "av", "independent")
        base = dict(next(r for r in self.rows if grid_of(r) == target))
        self.replace(target, **passing(dict(base)))
        self.assertEqual(self.check()["status"]["已验"], 1)
        all_pass = passing(dict(base))
        self.replace(target, status="已验", evidence="", reason="", stages=dict(all_pass["stages"]))
        with self.assertRaisesRegex(ValueError, "已验 without evidence"):
            self.check()
        stages = dict(all_pass["stages"], interact="未验")
        self.replace(target, evidence="ref:sha", stages=stages)
        with self.assertRaisesRegex(ValueError, "已验 with open stages"):
            self.check()
        stages["interact"] = "不适用"
        self.replace(target, stages=stages)
        with self.assertRaisesRegex(ValueError, "stage 不适用 without basis"):
            self.check()
        self.replace(target, status="不适用")
        with self.assertRaisesRegex(ValueError, "不适用 without basis"):
            self.check()
        self.replace(target, status="失败", reason="")
        with self.assertRaisesRegex(ValueError, "open row without reason"):
            self.check()

    def test_zero_execution_cannot_be_delivered(self):
        self.doc["batches"]["工具"] = "delivered"
        with self.assertRaisesRegex(ValueError, "declared delivered without an executed row"):
            self.check()
        self.doc["batches"]["工具"] = "partial"
        with self.assertRaisesRegex(ValueError, "declared partial without an executed row"):
            self.check()
        self.doc["batches"]["工具"] = "open"
        self.check()
        for index, item in enumerate(self.rows):
            if grid_of(item) == ("011-calculator", "av", "independent"):
                self.rows[index] = passing(dict(item))
        self.doc["batches"]["工具"] = "delivered"
        with self.assertRaisesRegex(ValueError, "delivered with open rows"):
            self.check()
        for index, item in enumerate(self.rows):
            if item["batch"] == "工具":
                self.rows[index] = passing(dict(item))
        self.assertEqual(self.check()["status"]["已验"], 12)

    def test_clone_deltas_must_be_recorded_and_block_delivery(self):
        self.doc["clone_heads"]["015-notes"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "unrecorded clone deltas.*015-notes"):
            self.check()
        delta = {"entry": "015-notes", "adopted": FULL, "head": "b" * 40, "kind": "docs", "owner": "", "condition": ""}
        self.doc["deltas"].append(dict(delta, entry="013-todo"))
        with self.assertRaisesRegex(ValueError, "unchanged or unknown entry"):
            self.check()
        self.doc["deltas"] = [dict(delta, kind="source")]
        with self.assertRaisesRegex(ValueError, "source delta without owner"):
            self.check()
        self.doc["deltas"] = [dict(delta, kind="source", owner="TERM-000", condition="复验退出阶段")]
        self.assertEqual(self.check()["source_deltas"], ["015-notes"])
        for index, item in enumerate(self.rows):
            if item["batch"] == "首发":
                self.rows[index] = passing(dict(item))
        self.doc["batches"]["首发"] = "delivered"
        with self.assertRaisesRegex(ValueError, "delivered with source deltas"):
            self.check()
        self.doc["deltas"] = [delta]
        self.doc["batches"]["首发"] = "delivered"
        self.assertEqual(self.check()["status"]["已验"], 20)
        self.doc["deltas"].append(delta)
        with self.assertRaisesRegex(ValueError, "duplicate delta"):
            self.check()

    def test_pin_revision_and_binding(self):
        self.rows[0]["pin"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "row pin differs"):
            self.check()
        self.setUp()
        self.doc["os_revision"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "OS revision differs"):
            self.check()
        self.doc["os_revision"] = "c" * 40
        self.doc["inventory_binding"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            self.check()
        self.doc["inventory_binding"] = ledger.binding(self.inv)
        self.inv["entries"]["015-notes"]["check"] = "另一场景"
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            self.check()
        self.inv["entries"]["015-notes"]["check"] = "样例场景"
        rebuilt = dict(self.inv, entries={k: dict(v, source={"pin": None}) for k, v in self.inv["entries"].items()})
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            ledger.check(self.doc, rebuilt)
        rebuilt["entries"] = self.inv["entries"]
        self.assertEqual(ledger.binding(rebuilt), ledger.binding(self.inv))
        self.rows[0]["adopted"] = "abc"
        with self.assertRaisesRegex(ValueError, "full Git revision"):
            self.check()
        self.doc["target"] = "windows_native"
        with self.assertRaisesRegex(ValueError, "not a spark_native record"):
            self.check()

    def test_cli_check_and_render(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            inv, doc = work / "inventory.json", work / "ledger.json"
            inv.write_bytes(ledger.encode(self.inv))
            doc.write_bytes(ledger.encode(self.doc))
            cmd = [sys.executable, "-B", str(SCRIPTS / "m35_spark_ledger.py")]

            def run(*args):
                return subprocess.run(cmd + list(args), capture_output=True, text=True)

            self.assertEqual(run("check", "--ledger", str(doc), "--inventory", str(inv)).returncode, 0)
            text = run("render", "--ledger", str(doc), "--inventory", str(inv))
            self.assertEqual(text.returncode, 0)
            self.assertIn("| `015-notes` | 首发 | av/independent |", text.stdout)
            self.doc["rows"].pop()
            doc.write_bytes(ledger.encode(self.doc))
            bad = run("check", "--ledger", str(doc), "--inventory", str(inv))
            self.assertEqual((bad.returncode, "ledger rejected" in bad.stderr), (1, True))


if __name__ == "__main__":
    unittest.main()
