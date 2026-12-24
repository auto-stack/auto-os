#!/usr/bin/env python3
"""Reusable QMP driver & strict business-evidence validators for Aunix/ARM64 COSMIC guests.

Used by PLAN-113 T-04/T-05 (and future S5b-K runs) without embedding passwords or
modifying frozen app sources.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import socket
import struct
import sys
import time
from typing import Any

FROZEN_EXPLORER_COMMIT = "73807229fa264ab7dd716a8212fb9543d1f07e24"
FROZEN_EXPLORER_TREE = "7d3ba5c1a02163273057ecbefe93c50e91dc83dc"
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

_SHIFT_MAP: dict[str, str] = {
    "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7",
    "*": "8", "(": "9", ")": "0", "_": "minus", "+": "equal",
    "{": "bracket_left", "}": "bracket_right", "|": "backslash",
    ":": "semicolon", '"': "apostrophe", "<": "comma", ">": "dot",
    "?": "slash", "~": "grave_accent",
}

_CHAR_MAP: dict[str, str] = {
    " ": "spc", "\n": "ret", "\t": "tab", "-": "minus", "=": "equal",
    "[": "bracket_left", "]": "bracket_right", "\\": "backslash",
    ";": "semicolon", "'": "apostrophe", ",": "comma", ".": "dot",
    "/": "slash", "`": "grave_accent",
}


def qkey_combo_for_char(ch: str) -> list[str]:
    """Return QMP QKeyCode sequence (modifier first) for a printable ASCII char."""
    if len(ch) != 1:
        raise ValueError(f"expected single char, got {ch!r}")
    if "a" <= ch <= "z" or "0" <= ch <= "9":
        return [ch]
    if "A" <= ch <= "Z":
        return ["shift", ch.lower()]
    if ch in _CHAR_MAP:
        return [_CHAR_MAP[ch]]
    if ch in _SHIFT_MAP:
        return ["shift", _SHIFT_MAP[ch]]
    raise ValueError(f"unsupported ASCII char for QMP send-key: {ch!r}")


def abs_tablet_coord(px: int, dim: int) -> int:
    """Convert pixel coordinate [0, dim-1] to virtio-tablet abs axis [0, 32767]."""
    if dim <= 1:
        raise ValueError(f"invalid dimension: {dim}")
    clamped = max(0, min(dim - 1, int(px)))
    return round(clamped * 32767 / (dim - 1))


class QmpClient:
    """Minimal private Unix-socket QMP client for same-round QEMU console.sock."""

    def __init__(self, sock_path: Path, timeout: float = 15.0) -> None:
        self.sock_path = Path(sock_path)
        self.timeout = timeout
        self._buf = b""
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(timeout)
        self.sock.connect(str(self.sock_path))
        self.greeting = self._read_msg()
        self.execute("qmp_capabilities")

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self) -> "QmpClient":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _read_msg(self) -> dict[str, Any]:
        while b"\n" not in self._buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("QMP closed unexpectedly")
            self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        return json.loads(line.decode("utf-8"))

    def execute(self, cmd: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"execute": cmd}
        if arguments:
            payload["arguments"] = arguments
        self.sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        while True:
            msg = self._read_msg()
            if "event" in msg:
                continue
            if "error" in msg:
                raise RuntimeError(f"QMP {cmd} failed: {msg['error']}")
            return msg.get("return", {})

    def screendump(self, out_ppm: Path) -> Path:
        out_ppm = Path(out_ppm)
        out_ppm.parent.mkdir(parents=True, exist_ok=True)
        self.execute("screendump", {"filename": str(out_ppm)})
        return out_ppm

    def send_key(self, qkeys: list[str], hold_time_ms: int = 40) -> None:
        keys = [{"type": "qcode", "data": k} for k in qkeys]
        self.execute("send-key", {"keys": keys, "hold-time": hold_time_ms})

    def type_text(self, text: str, delay_s: float = 0.03, enter: bool = False) -> None:
        for ch in text:
            self.send_key(qkey_combo_for_char(ch), hold_time_ms=25)
            if delay_s > 0:
                time.sleep(delay_s)
        if enter:
            time.sleep(0.05)
            self.send_key(["ret"], hold_time_ms=40)

    def move_abs(self, x: int, y: int, width: int, height: int) -> None:
        ax = abs_tablet_coord(x, width)
        ay = abs_tablet_coord(y, height)
        self.execute("input-send-event", {"events": [
            {"type": "abs", "data": {"axis": "x", "value": ax}},
            {"type": "abs", "data": {"axis": "y", "value": ay}},
        ]})

    def click(self, x: int, y: int, width: int, height: int, button: str = "left") -> None:
        self.move_abs(x, y, width, height)
        time.sleep(0.06)
        self.execute("input-send-event", {"events": [
            {"type": "btn", "data": {"down": True, "button": button}},
        ]})
        time.sleep(0.05)
        self.execute("input-send-event", {"events": [
            {"type": "btn", "data": {"down": False, "button": button}},
        ]})
        time.sleep(0.08)

    def double_click(self, x: int, y: int, width: int, height: int) -> None:
        self.click(x, y, width, height)
        time.sleep(0.09)
        self.click(x, y, width, height)


def _req(cond: bool, msg: str, errs: list[str]) -> None:
    if not cond:
        errs.append(msg)


def _validate_common_guest(rec: dict[str, Any], mode: str, errs: list[str]) -> None:
    _req(rec.get("platform") == "aunix-arm64-kvm", f"wrong platform: {rec.get('platform')}", errs)
    _req(rec.get("arch") == "aarch64", f"wrong arch: {rec.get('arch')}", errs)
    _req(rec.get("session") == "cosmic-wayland", f"wrong session: {rec.get('session')}", errs)
    _req(rec.get("accel") == "kvm", f"missing kvm accel: {rec.get('accel')}", errs)
    _req(rec.get("wayland_verified") is True, "wayland_verified must be true", errs)
    _req(rec.get("display_unset") is True, "DISPLAY must be unset for pure Wayland guest", errs)
    _req(rec.get("os111_session_rc") == 0, f"os111-session rc != 0: {rec.get('os111_session_rc')}", errs)
    _req(rec.get("orphans") == [], f"orphans present: {rec.get('orphans')}", errs)
    _req(bool(SHA256_RE.fullmatch(str(rec.get("root_raw_before", ""))))
         and rec.get("root_raw_before") == rec.get("root_raw_after"),
         "root.raw sha256 missing or changed", errs)
    _req(isinstance(rec.get("guest_pid"), int) and rec["guest_pid"] > 0, "missing guest_pid", errs)
    _req(rec.get("first_frame_only") is not True, "first-frame-only evidence cannot pass business gate", errs)
    if mode == "a2r-rq":
        _req(rec.get("rq_adopted") is True, "a2r-rq requires rq_adopted", errs)
        _req(rec.get("host_lost_rc") == 0, f"a2r-rq requires host_lost_rc == 0, got {rec.get('host_lost_rc')}", errs)
        _req(isinstance(rec.get("rq_reconnect_pid"), int) and rec["rq_reconnect_pid"] > 0,
             "a2r-rq requires rq_reconnect_pid", errs)


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def validate_notes_receipt(rec: dict[str, Any], mode: str) -> tuple[bool, list[str]]:
    """Validate real interactive Aunix/ARM64 Notes business & recovery receipt."""
    errs: list[str] = []
    _validate_common_guest(rec, mode, errs)
    _req(rec.get("ui_triggered") is True, "notes must be ui_triggered", errs)
    title = str(rec.get("note_title", ""))
    _req(_has_cjk(title), f"note_title must contain Chinese characters: {title!r}", errs)
    _req(rec.get("ui_matches_sqlite") is True, "notes UI must match SQLite row after save", errs)
    _req(rec.get("ro_dir_rejected") is True, "notes read-only rejection not proven", errs)
    _req(rec.get("ro_db_sha_preserved") is True, "notes DB sha changed under read-only dir", errs)
    _req(rec.get("ro_draft_preserved") is True, "notes draft lost under read-only dir", errs)
    _req(rec.get("ro_visible_error") is True, "notes visible error missing under read-only dir", errs)
    _req(rec.get("retry_save_ok") is True, "notes retry save after restore failed", errs)
    _req(rec.get("retry_dup_rows") == 0, f"notes retry created duplicate rows: {rec.get('retry_dup_rows')}", errs)
    gp = rec.get("guest_pid")
    rp = rec.get("reopen_pid")
    _req(isinstance(rp, int) and rp > 0 and rp != gp, "notes reopen must use fresh PID", errs)
    _req(rec.get("reopen_ui_matches_sqlite") is True, "notes reopen UI must match SQLite row", errs)
    return not errs, errs


def _check_receiver(label: str, rv: Any, expected_path: str, errs: list[str]) -> None:
    if not isinstance(rv, dict):
        errs.append(f"explorer {label} receiver evidence missing")
        return
    _req(rv.get("invoked") is True, f"explorer {label} receiver not invoked", errs)
    _req(isinstance(rv.get("count"), int) and rv["count"] >= 1,
         f"explorer {label} receiver count < 1", errs)
    args = rv.get("args")
    _req(isinstance(args, list) and len(args) >= 1 and args[0] == expected_path,
         f"explorer {label} receiver args mismatch: {args!r} != [{expected_path!r}, ...]", errs)
    _req(rv.get("target_content_match") is True,
         f"explorer {label} receiver target content mismatch", errs)


def validate_explorer_receipt(rec: dict[str, Any], mode: str) -> tuple[bool, list[str]]:
    """Validate real interactive frozen Explorer (73807229) business & recovery receipt."""
    errs: list[str] = []
    _validate_common_guest(rec, mode, errs)
    _req(rec.get("source_commit") == FROZEN_EXPLORER_COMMIT,
         f"explorer source_commit mismatch: {rec.get('source_commit')}", errs)
    _req(rec.get("source_tree") == FROZEN_EXPLORER_TREE,
         f"explorer source_tree mismatch: {rec.get('source_tree')}", errs)
    target = str(rec.get("target_path", ""))
    _req(_has_cjk(target) and " " in target,
         f"explorer target_path must contain Chinese and space: {target!r}", errs)
    _check_receiver("dblclick", rec.get("dblclick_receiver"), target, errs)
    _check_receiver("enter", rec.get("enter_receiver"), target, errs)
    _req(rec.get("copy_conflict_rejected") is True, "explorer copy conflict not rejected/cancelled", errs)
    _req(rec.get("copy_conflict_sha_preserved") is True, "explorer conflict altered original sha", errs)
    _req(rec.get("ro_dir_rejected") is True, "explorer RO dir refusal not proven", errs)
    _req(rec.get("ro_sha_preserved") is True, "explorer RO dir altered original sha", errs)
    gp = rec.get("guest_pid")
    rp = rec.get("reopen_pid")
    _req(isinstance(rp, int) and rp > 0 and rp != gp, "explorer reopen must use fresh PID", errs)
    return not errs, errs


def audit_s5bk_business(matrix: dict[str, Any]) -> tuple[bool, list[str]]:
    """Audit detailed business fields inside a plan-113-s5bk-matrix.json document."""
    errs: list[str] = []
    cells = matrix.get("cells")
    if not isinstance(cells, list):
        return False, ["matrix.cells must be a list"]
    for c in cells:
        if c.get("status") != "pass":
            continue
        app = c.get("app_id")
        mode = c.get("mode")
        ev = c.get("evidence") or {}
        if ev.get("first_frame_only") is True:
            errs.append(f"{app}/{mode}: first_frame_only cannot pass")
        if app == "015-notes":
            if ev.get("business_receipt"):
                ok, sub = validate_notes_receipt(ev["business_receipt"], mode)
                errs.extend(f"015-notes/{mode}: {m}" for m in sub)
            else:
                errs.append(f"015-notes/{mode}: missing business_receipt")
        elif app == "027-file-manager":
            if ev.get("business_receipt"):
                ok, sub = validate_explorer_receipt(ev["business_receipt"], mode)
                errs.extend(f"027-file-manager/{mode}: {m}" for m in sub)
            else:
                errs.append(f"027-file-manager/{mode}: missing business_receipt")
    return not errs, errs


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit-matrix")
    a.add_argument("--matrix", type=Path, required=True)
    s = sub.add_parser("screendump")
    s.add_argument("--sock", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "audit-matrix":
        data = json.loads(args.matrix.read_text(encoding="utf-8"))
        ok, errs = audit_s5bk_business(data)
        print(json.dumps({"ok": ok, "errors": errs}, ensure_ascii=False))
        return 0 if ok else 1
    if args.cmd == "screendump":
        with QmpClient(args.sock) as qmp:
            qmp.screendump(args.out)
        print(str(args.out))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
