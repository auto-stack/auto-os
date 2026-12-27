#!/usr/bin/env python3
"""
PLAN-145 (ACS-20B) End-to-End Verification Script (`acs.text-surface/1`).

Verifies on compiled `ui-desktop`:
  V-01: Cross-node reading-order selection, TableCell tab vs newline, dedup, modal layer & clip/viewport culling
  V-02: Zero-misfire interactive pickup mode (Button, MenuItem, TableHeader, WindowTitle, Popup, Toast, Notification, Canvas, Chart) & auto-restore
  V-03: Focus/IME/Terminal/Editor isolation (`Ctrl+Shift+C` reserved), protected/password unconditional exclusion & virtualization recycled row exclusion
  V-04: Dedicated Reader engine boundary (no forged annotation locator / no annotation callback) & multi-window switch clearing previous selection/pickup
  V-05: Full-range `content_rev` stale detection (including middle node mutation), ACS-12 single-write copy & content-free audit
  V-06: Security guardrails (cross-principal, unauthorized caller, symlink path, read-only zero disk pollution, corrupt `.corrupt.bak` quarantine & `--acs-text-surface-verify`)
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_cli(binary: str, args: list[str], expect_ok: bool = True):
    proc = subprocess.run(
        [binary, *args],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if expect_ok and proc.returncode != 0:
        raise AssertionError(
            f"CLI failed unexpectedly (rc={proc.returncode})\nargs={args}\nstdout={proc.stdout}\nstderr={proc.stderr}"
        )
    if not expect_ok and proc.returncode == 0:
        raise AssertionError(
            f"CLI succeeded unexpectedly\nargs={args}\nstdout={proc.stdout}"
        )
    return proc


def op_json(binary: str, state_dir: Path, op: str, extra: list[str], expect_ok: bool = True):
    proc = run_cli(
        binary,
        ["--acs-text-surface-op", op, "--state-dir", str(state_dir), *extra],
        expect_ok=expect_ok,
    )
    if expect_ok:
        return json.loads(proc.stdout)
    return proc


def write_req(tmp: Path, name: str, payload: dict) -> Path:
    p = tmp / name
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return p


def mk_node(
    nid: int,
    rev: int,
    kind: dict,
    role: str,
    text: str,
    x: float,
    y: float,
    w: float = 120.0,
    h: float = 24.0,
    modal_layer: int = 0,
    interactive: bool = False,
    protected: bool = False,
    selectable: bool = True,
    visible: bool = True,
    recycled_virtual: bool = False,
    clip: dict | None = None,
    order_hint: int | None = None,
) -> dict:
    return {
        "id": nid,
        "content_rev": rev,
        "kind": kind,
        "ui_role": role,
        "text": text,
        "bounds": {"x": x, "y": y, "width": w, "height": h},
        "modal_layer": modal_layer,
        "interactive": interactive,
        "protected": protected,
        "selectable": selectable,
        "visible": visible,
        "recycled_virtual": recycled_virtual,
        "clip": clip,
        "order_hint": nid if order_hint is None else order_hint,
    }


def case_v01(binary: str):
    """V-01: Cross-node reading order, TableCell \\t vs \\n, 80% overlap dedup, modal & viewport culling."""
    with tempfile.TemporaryDirectory(prefix="acs20b-v01-") as td:
        tmp = Path(td)
        state = tmp / "state"
        req = write_req(
            tmp,
            "reg.json",
            {
                "caller": "auto-os-config",
                "principal": "alice",
                "window_id": "win-settings",
                "app_id": "auto-os-config",
                "engine_kind": "auto_ui_standard",
                "active_modal_layer": 0,
                "viewport": {"x": 0.0, "y": 0.0, "width": 800.0, "height": 500.0},
                "focus_state": "display_text",
                "nodes": [
                    # Out-of-order insertion to prove reading-order sort (y_tolerance=6)
                    mk_node(2, 1, {"type": "table_cell", "row": 0, "col": 1}, "table_cell", "150%", 180.0, 12.0),
                    mk_node(1, 1, {"type": "table_cell", "row": 0, "col": 0}, "table_header", "Display Scale", 10.0, 10.0),
                    # Overlapping duplicate (>=80% overlap, same text) must be deduped
                    mk_node(9, 1, {"type": "display_text"}, "settings_label", "Display Scale", 10.0, 10.0),
                    # Next row paragraph
                    mk_node(3, 1, {"type": "display_text"}, "paragraph", "中文说明 😀", 10.0, 50.0),
                    # Clipped / outside viewport node must be excluded
                    mk_node(4, 1, {"type": "display_text"}, "paragraph", "OFFSCREEN_TEXT", 10.0, 900.0),
                    # Hidden node must be excluded
                    mk_node(5, 1, {"type": "display_text"}, "paragraph", "HIDDEN_TEXT", 10.0, 80.0, visible=False),
                    # Modal layer 1 node excluded while active_modal_layer == 0
                    mk_node(6, 1, {"type": "popover_text"}, "popup", "MODAL_DIALOG", 10.0, 120.0, modal_layer=1),
                ],
            },
        )
        op_json(binary, state, "register-window", ["--request-json", str(req)])
        vis = op_json(
            binary,
            state,
            "select-visible-all",
            ["--caller", "auto-os-config", "--principal", "alice", "--window-id", "win-settings"],
        )
        assert vis["preview_text"] == "Display Scale\t150%\n中文说明 😀", vis
        copied = op_json(
            binary,
            state,
            "copy",
            ["--caller", "auto-os-config", "--principal", "alice", "--window-id", "win-settings"],
        )
        assert copied["copied_text"] == "Display Scale\t150%\n中文说明 😀", copied
        assert copied["clipboard_write_count"] == 1

        # Reverse cross-block range (head before anchor)
        rev = op_json(
            binary,
            state,
            "select-cross-block",
            [
                "--caller", "auto-os-config",
                "--principal", "alice",
                "--window-id", "win-settings",
                "--anchor-node", "3",
                "--anchor-offset", str(len("中文".encode("utf-8"))),
                "--head-node", "1",
                "--head-offset", "8",
            ],
        )
        assert rev["preview_text"] == "Scale\t150%\n中文", rev

        # Switch to modal layer 1 -> background layer 0 strictly isolated!
        upd = write_req(
            tmp,
            "upd_modal.json",
            {
                "caller": "auto-os-config",
                "principal": "alice",
                "window_id": "win-settings",
                "active_modal_layer": 1,
                "viewport": None,
                "nodes": [
                    mk_node(1, 1, {"type": "display_text"}, "settings_label", "BG_TEXT", 10.0, 10.0, modal_layer=0),
                    mk_node(6, 1, {"type": "popover_text"}, "popup", "MODAL_DIALOG", 10.0, 120.0, modal_layer=1),
                ],
            },
        )
        op_json(binary, state, "update-nodes", ["--request-json", str(upd)])
        vis_m = op_json(
            binary,
            state,
            "select-visible-all",
            ["--caller", "auto-os-config", "--principal", "alice", "--window-id", "win-settings"],
        )
        assert vis_m["preview_text"] == "MODAL_DIALOG", vis_m


def case_v02(binary: str):
    """V-02: Zero-misfire interactive pickup across Button/Menu/TableHeader/Title/Toast/Notification/Canvas/Chart."""
    with tempfile.TemporaryDirectory(prefix="acs20b-v02-") as td:
        tmp = Path(td)
        state = tmp / "state"
        req = write_req(
            tmp,
            "reg.json",
            {
                "caller": "shell-notifications",
                "principal": "alice",
                "window_id": "win-shell",
                "app_id": "shell-notifications",
                "engine_kind": "auto_ui_standard",
                "active_modal_layer": 0,
                "viewport": {"x": 0.0, "y": 0.0, "width": 1000.0, "height": 800.0},
                "focus_state": "display_text",
                "nodes": [
                    mk_node(1, 1, {"type": "window_chrome"}, "window_title", "System Monitor", 10.0, 5.0, interactive=True, selectable=False),
                    mk_node(2, 1, {"type": "interactive_label"}, "button", "Restart Service", 10.0, 40.0, interactive=True, selectable=False),
                    mk_node(3, 1, {"type": "popover_text"}, "menu_item", "Export Diagnostics", 10.0, 80.0, interactive=True, selectable=False),
                    mk_node(4, 1, {"type": "table_cell", "row": 0, "col": 0}, "table_header", "CPU % ▲", 10.0, 120.0, interactive=True, selectable=False),
                    mk_node(5, 1, {"type": "popover_text"}, "toast", "Saved 3 items", 10.0, 160.0, interactive=True, selectable=False),
                    mk_node(6, 1, {"type": "display_text"}, "notification", "Download complete: pkg.zip", 10.0, 200.0, interactive=True, selectable=False),
                    mk_node(7, 1, {"type": "canvas_text"}, "canvas", "Canvas Node A1", 10.0, 240.0, interactive=True, selectable=False),
                    mk_node(8, 1, {"type": "canvas_text"}, "chart", "Peak 92.4%", 10.0, 280.0, interactive=True, selectable=False),
                ],
            },
        )
        op_json(binary, state, "register-window", ["--request-json", str(req)])

        # Enter pickup mode with auto_exit=false to test multiple surfaces, then auto_exit=true
        op_json(
            binary,
            state,
            "enter-pickup",
            ["--caller", "shell-notifications", "--principal", "alice", "--window-id", "win-shell", "--auto-exit", "false"],
        )

        # Pointer clicks during pickup MUST be intercepted (zero misfire!)
        ptr = op_json(
            binary,
            state,
            "dispatch-pointer",
            ["--caller", "shell-notifications", "--principal", "alice", "--window-id", "win-shell", "--x", "30", "--y", "50"],
        )
        assert ptr["intercepted"] is True and ptr["underlying_activated"] is False, ptr

        expected = [
            (15.0, "System Monitor", "window_title"),
            (50.0, "Restart Service", "button"),
            (90.0, "Export Diagnostics", "menu_item"),
            (130.0, "CPU % ▲", "table_header"),
            (170.0, "Saved 3 items", "toast"),
            (210.0, "Download complete: pkg.zip", "notification"),
            (250.0, "Canvas Node A1", "canvas"),
            (290.0, "Peak 92.4%", "chart"),
        ]
        for y, want_text, want_role in expected:
            hit = op_json(
                binary,
                state,
                "pickup-hit",
                ["--caller", "shell-notifications", "--principal", "alice", "--window-id", "win-shell", "--x", "30", "--y", str(y)],
            )
            assert hit["text"] == want_text and hit["ui_role"] == want_role, hit

        # Switch to auto-exit=true and copy -> must write once and restore normal interaction!
        op_json(
            binary,
            state,
            "enter-pickup",
            ["--caller", "shell-notifications", "--principal", "alice", "--window-id", "win-shell", "--auto-exit", "true"],
        )
        op_json(
            binary,
            state,
            "pickup-hit",
            ["--caller", "shell-notifications", "--principal", "alice", "--window-id", "win-shell", "--x", "30", "--y", "290"],
        )
        cp = op_json(
            binary,
            state,
            "copy",
            ["--caller", "shell-notifications", "--principal", "alice", "--window-id", "win-shell"],
        )
        assert cp["copied_text"] == "Peak 92.4%" and cp["pickup_exited"] is True, cp

        # After auto-exit, pointer delivers normally again
        ptr2 = op_json(
            binary,
            state,
            "dispatch-pointer",
            ["--caller", "shell-notifications", "--principal", "alice", "--window-id", "win-shell", "--x", "30", "--y", "50"],
        )
        assert ptr2["intercepted"] is False and ptr2["underlying_activated"] is True, ptr2


def case_v03(binary: str):
    """V-03: Focus/IME/Terminal/Editor isolation, protected exclusion & virtualized recycled exclusion."""
    with tempfile.TemporaryDirectory(prefix="acs20b-v03-") as td:
        tmp = Path(td)
        state = tmp / "state"
        req = write_req(
            tmp,
            "reg_term.json",
            {
                "caller": "auto-term",
                "principal": "alice",
                "window_id": "win-term",
                "app_id": "auto-term",
                "engine_kind": "terminal",
                "active_modal_layer": 0,
                "viewport": {"x": 0.0, "y": 0.0, "width": 800.0, "height": 600.0},
                "focus_state": "display_text",
                "nodes": [
                    mk_node(1, 1, {"type": "display_text"}, "code_block", "$ ls -la", 10.0, 10.0),
                    mk_node(2, 1, {"type": "display_text"}, "password_field", "SSH_KEY_SECRET", 10.0, 40.0, protected=True, selectable=True),
                    mk_node(3, 1, {"type": "display_text"}, "paragraph", "RECYCLED_VIRTUAL_ROW", 10.0, 70.0, recycled_virtual=True),
                ],
            },
        )
        op_json(binary, state, "register-window", ["--request-json", str(req)])

        # Protected & recycled rows excluded from visible_all
        vis = op_json(
            binary,
            state,
            "select-visible-all",
            ["--caller", "auto-term", "--principal", "alice", "--window-id", "win-term"],
        )
        assert vis["preview_text"] == "$ ls -la", vis

        # Direct selection of protected node blocked even with selectable=true
        p_err = op_json(
            binary,
            state,
            "select-cross-block",
            [
                "--caller", "auto-term", "--principal", "alice", "--window-id", "win-term",
                "--anchor-node", "2", "--anchor-offset", "0", "--head-node", "2", "--head-offset", "5",
            ],
            expect_ok=False,
        )
        assert "protected_content_blocked" in p_err.stderr, p_err.stderr

        # Pickup mode ALSO unconditionally blocks protected node
        op_json(binary, state, "enter-pickup", ["--caller", "auto-term", "--principal", "alice", "--window-id", "win-term"])
        pp_err = op_json(
            binary,
            state,
            "pickup-hit",
            ["--caller", "auto-term", "--principal", "alice", "--window-id", "win-term", "--x", "30", "--y", "50"],
            expect_ok=False,
        )
        assert "protected_content_blocked" in pp_err.stderr, pp_err.stderr

        # Terminal focus clears pickup/selection and yields shortcuts (reserves ctrl_shift_c)
        op_json(binary, state, "set-focus", ["--caller", "auto-term", "--principal", "alice", "--window-id", "win-term", "--focus", "terminal"])
        fy = op_json(
            binary,
            state,
            "select-visible-all",
            ["--caller", "auto-term", "--principal", "alice", "--window-id", "win-term"],
            expect_ok=False,
        )
        assert "focus_yielded" in fy.stderr and "ctrl_shift_c" in fy.stderr, fy.stderr

        # IME composing focus also yields
        op_json(binary, state, "set-focus", ["--caller", "auto-term", "--principal", "alice", "--window-id", "win-term", "--focus", "ime_composing"])
        fy_ime = op_json(
            binary,
            state,
            "enter-pickup",
            ["--caller", "auto-term", "--principal", "alice", "--window-id", "win-term"],
            expect_ok=False,
        )
        assert "focus_yielded" in fy_ime.stderr and "ime_composition" in fy_ime.stderr, fy_ime.stderr


def case_v04(binary: str):
    """V-04: Dedicated Reader engine (no forged annotation locator) & multi-window switch clearing."""
    with tempfile.TemporaryDirectory(prefix="acs20b-v04-") as td:
        tmp = Path(td)
        state = tmp / "state"
        req_r = write_req(
            tmp,
            "reg_reader.json",
            {
                "caller": "018-book-reader",
                "principal": "alice",
                "window_id": "win-reader",
                "app_id": "018-book-reader",
                "engine_kind": "reader",
                "active_modal_layer": 0,
                "viewport": None,
                "focus_state": "display_text",
                "nodes": [
                    mk_node(1, 1, {"type": "rich_text"}, "rich_paragraph", "Section 1", 10.0, 10.0),
                    mk_node(2, 1, {"type": "rich_text"}, "rich_paragraph", "Section 2", 10.0, 40.0),
                ],
            },
        )
        op_json(binary, state, "register-window", ["--request-json", str(req_r)])
        op_json(
            binary,
            state,
            "select-cross-block",
            [
                "--caller", "018-book-reader", "--principal", "alice", "--window-id", "win-reader",
                "--anchor-node", "1", "--anchor-offset", "0", "--head-node", "2", "--head-offset", "9",
            ],
        )
        cp = op_json(
            binary,
            state,
            "copy",
            ["--caller", "018-book-reader", "--principal", "alice", "--window-id", "win-reader"],
        )
        assert cp["copied_text"] == "Section 1\nSection 2", cp
        assert cp["annotation_locator"] is None and cp["annotation_callback_invoked"] is False, cp
        assert cp["native_commands_preserved"] is True

        # Register editor window -> switching active window clears win-reader's active selection!
        req_e = write_req(
            tmp,
            "reg_editor.json",
            {
                "caller": "jade-edit",
                "principal": "alice",
                "window_id": "win-editor",
                "app_id": "jade-edit",
                "engine_kind": "editor",
                "active_modal_layer": 0,
                "viewport": None,
                "focus_state": "editable_input",
                "nodes": [
                    mk_node(1, 1, {"type": "display_text"}, "code_block", "fn main() {}", 10.0, 10.0),
                ],
            },
        )
        op_json(binary, state, "register-window", ["--request-json", str(req_e)])
        stale_cp = op_json(
            binary,
            state,
            "copy",
            ["--caller", "018-book-reader", "--principal", "alice", "--window-id", "win-reader"],
            expect_ok=False,
        )
        assert "selection_empty" in stale_cp.stderr, stale_cp.stderr


def case_v05(binary: str):
    """V-05: Middle-node content_rev stale detection, ACS-12 single-write copy & content-free audit."""
    with tempfile.TemporaryDirectory(prefix="acs20b-v05-") as td:
        tmp = Path(td)
        state = tmp / "state"
        nodes = [
            mk_node(1, 1, {"type": "display_text"}, "paragraph", "Alpha", 10.0, 10.0),
            mk_node(2, 1, {"type": "display_text"}, "paragraph", "SENSITIVE_MIDDLE_BODY", 10.0, 40.0),
            mk_node(3, 1, {"type": "display_text"}, "paragraph", "Gamma", 10.0, 70.0),
        ]
        req = write_req(
            tmp,
            "reg.json",
            {
                "caller": "desktop-host",
                "principal": "alice",
                "window_id": "win-1",
                "app_id": "auto-os-config",
                "engine_kind": "auto_ui_standard",
                "active_modal_layer": 0,
                "viewport": None,
                "focus_state": "display_text",
                "nodes": nodes,
            },
        )
        op_json(binary, state, "register-window", ["--request-json", str(req)])
        op_json(
            binary,
            state,
            "select-cross-block",
            [
                "--caller", "desktop-host", "--principal", "alice", "--window-id", "win-1",
                "--anchor-node", "1", "--anchor-offset", "0", "--head-node", "3", "--head-offset", "5",
            ],
        )

        # Mutate middle node rev -> copy must reject with selection_stale & 0 clipboard writes
        nodes2 = [dict(n) for n in nodes]
        nodes2[1]["content_rev"] = 2
        upd = write_req(
            tmp,
            "upd.json",
            {
                "caller": "desktop-host",
                "principal": "alice",
                "window_id": "win-1",
                "active_modal_layer": None,
                "viewport": None,
                "nodes": nodes2,
            },
        )
        op_json(binary, state, "update-nodes", ["--request-json", str(upd)])
        err = op_json(
            binary,
            state,
            "copy",
            ["--caller", "desktop-host", "--principal", "alice", "--window-id", "win-1"],
            expect_ok=False,
        )
        assert "selection_stale" in err.stderr, err.stderr
        st = op_json(binary, state, "status", [])
        assert st["clipboard_write_count"] == 0, st

        # Content-free audit check
        audit_raw = json.dumps(op_json(binary, state, "audit-tail", ["--limit", "50"]))
        assert "SENSITIVE_MIDDLE_BODY" not in audit_raw and "Alpha" not in audit_raw

        # P1-1 regression: un-recycling middle node or swapping Y order must return selection_stale
        nodes_r = [
            mk_node(1, 1, {"type": "display_text"}, "paragraph", "ABCDEF", 10.0, 10.0),
            mk_node(2, 1, {"type": "display_text"}, "paragraph", "INJECTED", 10.0, 40.0, recycled_virtual=True),
            mk_node(3, 1, {"type": "display_text"}, "paragraph", "123456", 10.0, 70.0),
        ]
        op_json(binary, state, "update-nodes", ["--request-json", str(write_req(tmp, "u_r1.json", {
            "caller": "desktop-host", "principal": "alice", "window_id": "win-1",
            "active_modal_layer": None, "viewport": None, "nodes": nodes_r,
        }))])
        op_json(binary, state, "select-cross-block", [
            "--caller", "desktop-host", "--principal", "alice", "--window-id", "win-1",
            "--anchor-node", "1", "--anchor-offset", "2", "--head-node", "3", "--head-offset", "4",
        ])
        nodes_r2 = [dict(n) for n in nodes_r]
        nodes_r2[1]["recycled_virtual"] = False
        op_json(binary, state, "update-nodes", ["--request-json", str(write_req(tmp, "u_r2.json", {
            "caller": "desktop-host", "principal": "alice", "window_id": "win-1",
            "active_modal_layer": None, "viewport": None, "nodes": nodes_r2,
        }))])
        e_mid = op_json(binary, state, "copy", ["--caller", "desktop-host", "--principal", "alice", "--window-id", "win-1"], expect_ok=False)
        assert "selection_stale" in e_mid.stderr, e_mid.stderr

        # Swap Y positions (no rev change) -> VisibleAll & CrossBlock both return selection_stale
        nodes_sw = [
            mk_node(1, 1, {"type": "display_text"}, "paragraph", "First", 10.0, 10.0),
            mk_node(3, 1, {"type": "display_text"}, "paragraph", "Second", 10.0, 70.0),
        ]
        op_json(binary, state, "update-nodes", ["--request-json", str(write_req(tmp, "u_sw1.json", {
            "caller": "desktop-host", "principal": "alice", "window_id": "win-1",
            "active_modal_layer": None, "viewport": None, "nodes": nodes_sw,
        }))])
        op_json(binary, state, "select-visible-all", ["--caller", "desktop-host", "--principal", "alice", "--window-id", "win-1"])
        nodes_sw2 = [
            mk_node(1, 1, {"type": "display_text"}, "paragraph", "First", 10.0, 70.0),
            mk_node(3, 1, {"type": "display_text"}, "paragraph", "Second", 10.0, 10.0),
        ]
        op_json(binary, state, "update-nodes", ["--request-json", str(write_req(tmp, "u_sw2.json", {
            "caller": "desktop-host", "principal": "alice", "window_id": "win-1",
            "active_modal_layer": None, "viewport": None, "nodes": nodes_sw2,
        }))])
        e_sw = op_json(binary, state, "copy", ["--caller", "desktop-host", "--principal", "alice", "--window-id", "win-1"], expect_ok=False)
        assert "selection_stale" in e_sw.stderr, e_sw.stderr


def case_v06(binary: str):
    """V-06: Security guardrails (cross-principal, unauthorized caller, symlink, zero disk pollution, corrupt quarantine, verify CLI)."""
    with tempfile.TemporaryDirectory(prefix="acs20b-v06-") as td:
        tmp = Path(td)

        # Read-only status/matrix-report/audit on empty dir writes 0 lock/state files
        empty_dir = tmp / "empty"
        empty_dir.mkdir()
        st = op_json(binary, empty_dir, "status", [])
        assert st["window_count"] == 0 and len(st["matrix_categories"]) == 10
        mr = op_json(binary, empty_dir, "matrix-report", [])
        assert len(mr) == 10
        op_json(binary, empty_dir, "audit-tail", [])
        assert list(empty_dir.iterdir()) == [], f"read-only polluted dir: {list(empty_dir.iterdir())}"

        # Missing dir fails on set-focus without creating directory
        missing_dir = tmp / "never-created"
        op_json(
            binary,
            missing_dir,
            "set-focus",
            ["--caller", "desktop-host", "--principal", "alice", "--window-id", "w1", "--focus", "unfocused"],
            expect_ok=False,
        )
        assert not missing_dir.exists()

        # Symlink state dir rejected
        real_dir = tmp / "real"
        real_dir.mkdir()
        link_dir = tmp / "link"
        os.symlink(real_dir, link_dir)
        sy = op_json(binary, link_dir, "status", [], expect_ok=False)
        assert "path_rejected" in sy.stderr, sy.stderr

        # Unauthorized caller & cross-principal isolation
        state = tmp / "state"
        req = write_req(
            tmp,
            "reg.json",
            {
                "caller": "desktop-host",
                "principal": "alice",
                "window_id": "win-sec",
                "app_id": "auto-os-config",
                "engine_kind": "auto_ui_standard",
                "active_modal_layer": 0,
                "viewport": None,
                "focus_state": "display_text",
                "nodes": [mk_node(1, 1, {"type": "display_text"}, "paragraph", "Hi", 0.0, 0.0)],
            },
        )
        op_json(binary, state, "register-window", ["--request-json", str(req)])
        uc = op_json(
            binary,
            state,
            "select-visible-all",
            ["--caller", "rogue-app", "--principal", "alice", "--window-id", "win-sec"],
            expect_ok=False,
        )
        assert "caller_unauthorized" in uc.stderr, uc.stderr
        cp = op_json(
            binary,
            state,
            "select-visible-all",
            ["--caller", "desktop-host", "--principal", "bob", "--window-id", "win-sec"],
            expect_ok=False,
        )
        assert "cross_principal_denied" in cp.stderr, cp.stderr

        # P1-3: PasswordField with protected=false rejected
        bad_pw_req = write_req(tmp, "bad_pw.json", {
            "caller": "desktop-host", "principal": "alice", "window_id": "win-badpw",
            "app_id": "auto-os-config", "engine_kind": "auto_ui_standard",
            "active_modal_layer": 0, "viewport": None, "focus_state": "display_text",
            "nodes": [mk_node(1, 1, {"type": "display_text"}, "password_field", "SECRET", 0.0, 0.0, protected=False)],
        })
        bp = op_json(binary, state, "register-window", ["--request-json", str(bad_pw_req)], expect_ok=False)
        assert "protected_content_blocked" in bp.stderr, bp.stderr

        # P2-3: Strict --auto-exit rejects bogus value
        ae = op_json(binary, state, "enter-pickup", [
            "--caller", "desktop-host", "--principal", "alice", "--window-id", "win-sec", "--auto-exit", "bogus",
        ], expect_ok=False)
        assert "invalid --auto-exit" in ae.stderr, ae.stderr

        # P1-2 & P2-2: Two consecutive corruptions produce 2 distinct `.corrupt.bak.*` files
        state_file = state / "acs-text-surface-state.json"
        doc = json.loads(state_file.read_text(encoding="utf-8"))
        doc["active_window_id"] = "non-existent-win"
        state_file.write_text(json.dumps(doc), encoding="utf-8")
        q_err = op_json(binary, state, "status", [], expect_ok=False)
        assert "corrupt_state" in q_err.stderr, q_err.stderr
        state_file.write_text("{corrupt2", encoding="utf-8")
        q_err2 = op_json(binary, state, "status", [], expect_ok=False)
        assert "corrupt_state" in q_err2.stderr, q_err2.stderr
        baks = list(state.glob("*.corrupt.bak.*"))
        assert len(baks) == 2, baks

        # Built-in self-verify CLI
        ver_dir = tmp / "verify-cli"
        vp = run_cli(binary, ["--acs-text-surface-verify", "--work-dir", str(ver_dir)])
        vdoc = json.loads(vp.stdout)
        assert vdoc["contract"] == "acs.text-surface/1" and vdoc["status"] == "ok", vdoc


CASES = {
    "V-01": case_v01,
    "V-02": case_v02,
    "V-03": case_v03,
    "V-04": case_v04,
    "V-05": case_v05,
    "V-06": case_v06,
}


def main():
    parser = argparse.ArgumentParser(description="Verify PLAN-145 ACS-20B composite text surfaces")
    parser.add_argument("--binary", required=True, help="Path to ui-desktop binary")
    parser.add_argument("--case", default="all", help="Case ID (V-01..V-06) or 'all'")
    args = parser.parse_args()

    selected = list(CASES.keys()) if args.case == "all" else [args.case]
    passed = 0
    for cid in selected:
        if cid not in CASES:
            print(f"[FAIL] unknown case {cid}", file=sys.stderr)
            sys.exit(2)
        CASES[cid](args.binary)
        print(f"[PASS] {cid}")
        passed += 1
    print(f"SUMMARY: {passed}/{len(selected)} PASS")


if __name__ == "__main__":
    main()
