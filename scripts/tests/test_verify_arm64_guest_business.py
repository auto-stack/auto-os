#!/usr/bin/env python3
"""Fast deterministic unit tests for verify_arm64_guest_business.py."""

from __future__ import annotations

import copy
import sys
import time
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import verify_arm64_guest_business as gbiz

SHA_A = "a" * 64


def good_common() -> dict:
    return {
        "platform": "aunix-arm64-kvm",
        "arch": "aarch64",
        "session": "cosmic-wayland",
        "accel": "kvm",
        "wayland_verified": True,
        "display_unset": True,
        "os111_session_rc": 0,
        "orphans": [],
        "root_raw_before": SHA_A,
        "root_raw_after": SHA_A,
        "guest_pid": 2101,
        "reopen_pid": 2202,
        "rq_adopted": True,
        "host_lost_rc": 0,
        "rq_reconnect_pid": 2303,
    }


def good_notes() -> dict:
    d = good_common()
    d.update({
        "ui_triggered": True,
        "note_title": "中文测试笔记 OS113",
        "ui_matches_sqlite": True,
        "ro_dir_rejected": True,
        "ro_db_sha_preserved": True,
        "ro_draft_preserved": True,
        "ro_visible_error": True,
        "retry_save_ok": True,
        "retry_dup_rows": 0,
        "reopen_ui_matches_sqlite": True,
    })
    return d


def good_explorer() -> dict:
    target = "/home/observer/proof/中文 目录/目标 文件.txt"
    d = good_common()
    d.update({
        "source_commit": gbiz.FROZEN_EXPLORER_COMMIT,
        "source_tree": gbiz.FROZEN_EXPLORER_TREE,
        "target_path": target,
        "dblclick_receiver": {"invoked": True, "count": 1, "args": [target], "target_content_match": True},
        "enter_receiver": {"invoked": True, "count": 1, "args": [target], "target_content_match": True},
        "copy_conflict_rejected": True,
        "copy_conflict_sha_preserved": True,
        "ro_dir_rejected": True,
        "ro_sha_preserved": True,
    })
    return d


class GuestBusinessDriverTests(unittest.TestCase):
    def test_01_qkey_and_tablet_coords(self) -> None:
        self.assertEqual(gbiz.qkey_combo_for_char("a"), ["a"])
        self.assertEqual(gbiz.qkey_combo_for_char("Z"), ["shift", "z"])
        self.assertEqual(gbiz.qkey_combo_for_char(" "), ["spc"])
        self.assertEqual(gbiz.qkey_combo_for_char("/"), ["slash"])
        self.assertEqual(gbiz.abs_tablet_coord(0, 1280), 0)
        self.assertEqual(gbiz.abs_tablet_coord(1279, 1280), 32767)
        with self.assertRaises(ValueError):
            gbiz.qkey_combo_for_char("中")

    def test_02_valid_notes_ind_and_rq(self) -> None:
        for mode in ("a2r-independent", "a2r-rq"):
            ok, errs = gbiz.validate_notes_receipt(good_notes(), mode)
            self.assertTrue(ok, errs)

    def test_03_notes_rejects_first_frame_dup_ro_and_display(self) -> None:
        for mut in (
            lambda d: d.update({"first_frame_only": True}),
            lambda d: d.update({"retry_dup_rows": 1}),
            lambda d: d.update({"ro_db_sha_preserved": False}),
            lambda d: d.update({"display_unset": False}),
            lambda d: d.update({"reopen_pid": d["guest_pid"]}),
            lambda d: d.update({"ui_matches_sqlite": False}),
            lambda d: d.update({"note_title": "ascii only"}),
        ):
            rec = good_notes()
            mut(rec)
            ok, _ = gbiz.validate_notes_receipt(rec, "a2r-independent")
            self.assertFalse(ok)

    def test_04_valid_explorer_ind_and_rq(self) -> None:
        for mode in ("a2r-independent", "a2r-rq"):
            ok, errs = gbiz.validate_explorer_receipt(good_explorer(), mode)
            self.assertTrue(ok, errs)

    def test_05_explorer_rejects_missing_receiver_wrong_commit_and_rq(self) -> None:
        bad_commit = good_explorer()
        bad_commit["source_commit"] = "0afd1d5b93d35a4d8c59ec5e8194425cd3862d15"
        self.assertFalse(gbiz.validate_explorer_receipt(bad_commit, "a2r-independent")[0])

        no_enter = good_explorer()
        no_enter.pop("enter_receiver")
        self.assertFalse(gbiz.validate_explorer_receipt(no_enter, "a2r-independent")[0])

        bad_arg = good_explorer()
        bad_arg["dblclick_receiver"]["args"] = ["/wrong"]
        self.assertFalse(gbiz.validate_explorer_receipt(bad_arg, "a2r-independent")[0])

        no_rq = good_explorer()
        no_rq["host_lost_rc"] = 1
        self.assertFalse(gbiz.validate_explorer_receipt(no_rq, "a2r-rq")[0])

        dirty_raw = good_explorer()
        dirty_raw["root_raw_after"] = "b" * 64
        self.assertFalse(gbiz.validate_explorer_receipt(dirty_raw, "a2r-independent")[0])

    def test_06_audit_s5bk_business(self) -> None:
        m = {"cells": [
            {"app_id": "015-notes", "mode": "a2r-independent", "status": "pass",
             "evidence": {"business_receipt": good_notes()}},
            {"app_id": "027-file-manager", "mode": "a2r-rq", "status": "pass",
             "evidence": {"business_receipt": good_explorer()}},
            {"app_id": "015-notes", "mode": "av-independent", "status": "excluded"},
        ]}
        self.assertTrue(gbiz.audit_s5bk_business(m)[0])
        m2 = copy.deepcopy(m)
        m2["cells"][1]["evidence"].pop("business_receipt")
        self.assertFalse(gbiz.audit_s5bk_business(m2)[0])


if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromTestCase(GuestBusinessDriverTests)
    class TimedResult(unittest.TextTestResult):
        def startTest(self, test):
            self._t0 = time.monotonic()
            super().startTest(test)
        def stopTest(self, test):
            print(f"CASE {test.id()} {time.monotonic()-self._t0:.6f}s")
            super().stopTest(test)
    res = unittest.TextTestRunner(resultclass=TimedResult, verbosity=1).run(suite)
    raise SystemExit(0 if res.wasSuccessful() else 1)
