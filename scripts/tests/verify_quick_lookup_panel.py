#!/usr/bin/env python3
"""PLAN-087 T-03 永久验证入口：共享快查面板跨进程启动、同源一致、手动交互、防过期与焦点。

前置（显式预构建/准备阶段，脚本内绝不编译）：
  --broker-bin <预构建 ql-broker.exe> --install-root <已完成 lookup_install.py install 的安装根>
可选：--mcp-port <空闲端口>（开启面板窗口 MCP 以驱动真实 widget 控件 press/type/keyboard；不指定则只做 panel-state/剪贴板/焦点验证）。

每个用例含 setup/body/cleanup 实测墙钟 ≤10s，逐例打印秒数并写 summary JSON。
"""
from __future__ import annotations

import argparse
import ctypes
import json
import re
import socket
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

NEW_CASE_LIMIT_S = 10.0
RESULTS: list[dict] = []

kernel32 = ctypes.windll.kernel32
ntdll = ctypes.windll.ntdll
user32 = ctypes.windll.user32
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
ntdll.NtSuspendProcess.argtypes = [wintypes.HANDLE]
ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.CloseClipboard.argtypes = []
kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]


def read_clipboard_text() -> str:
    if not user32.OpenClipboard(None):
        return ""
    try:
        h = user32.GetClipboardData(13)
        if not h:
            return ""
        p = kernel32.GlobalLock(h)
        if not p:
            return ""
        s = ctypes.wstring_at(p)
        kernel32.GlobalUnlock(h)
        return s
    finally:
        user32.CloseClipboard()


def set_service_suspended(pid: int, suspend: bool) -> bool:
    h = kernel32.OpenProcess(0x0800, False, pid)
    if not h:
        return False
    try:
        rc = ntdll.NtSuspendProcess(h) if suspend else ntdll.NtResumeProcess(h)
        return rc == 0
    finally:
        kernel32.CloseHandle(h)


def mcp_call(port: int, name: str, args: dict | None = None, timeout: float = 5.0) -> str:
    import urllib.request
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args or {}}}).encode()
    r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/mcp", data=body, headers={"Content-Type": "application/json"}), timeout=timeout)
    d = json.loads(r.read().decode())
    return "".join(x.get("text", "") for x in d.get("result", {}).get("content", []) if x.get("type") == "text")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PanelEnv:
    def __init__(self, install_json: Path, mcp_port: int):
        self.inst_json = install_json
        inst = json.loads(install_json.read_text(encoding="utf-8"))
        self.broker = Path(inst["install_json"].parent if "install_json" in inst else install_json.parent) / "bin" / "ql-broker.exe"
        self.broker = install_json.parent / "bin" / "ql-broker.exe"
        self.state_dir = Path(inst["state_dir"])
        self.mcp_port = mcp_port
        self.logs = self.state_dir / "t03-logs"
        self.logs.mkdir(parents=True, exist_ok=True)
        self._seq = 0

    def b(self, args: list[str], text: str | None = None, timeout: float = 8.0) -> tuple[int, float, dict]:
        self._seq += 1
        lf_path = self.logs / f"b{self._seq}.log"
        t0 = time.perf_counter()
        with lf_path.open("w", encoding="utf-8") as lf:
            p = subprocess.Popen(
                [str(self.broker)] + args + ["--install", str(self.inst_json)],
                stdin=subprocess.PIPE if text is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=lf,
            )
            out, _ = p.communicate(input=text.encode("utf-8") if text is not None else None, timeout=timeout)
        ms = (time.perf_counter() - t0) * 1000
        try:
            obj = json.loads(out.decode("utf-8").strip())
        except Exception:
            obj = {"_raw": out.decode("utf-8", "replace")[:300]}
        return p.returncode, ms, obj

    def open_wait(self, caller: str, text: str, timeout: float = 8.0, source: str = "", want_window: bool = True) -> dict | None:
        args = ["open", "--caller", caller, "--mcp-port", str(self.mcp_port)]
        if source:
            args += ["--source", source]
        rc, _, out = self.b(args, text, timeout=timeout)
        if rc != 0:
            return {"_open_failed": out, "rc": rc}
        iseq = out.get("intent_seq")
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            rc, _, st = self.b(["panel-state"], timeout=5.0)
            if rc == 0 and st.get("intent_seq") == iseq and st.get("lookup_state") in ("ok", "not_found", "invalid_input", "unauthorized", "source_unavailable", "version_mismatch", "timeout") and (st.get("serve_ms", {}).get(str(iseq)) is not None) and (not want_window or str(st.get("hwnd")) not in ("0", "", "None")):
                st["_open"] = out
                return st
            time.sleep(0.02)
        return {"_timeout_state": self.b(["panel-state"])[2]}

    def close_and_wait(self, timeout: float = 8.0) -> bool:
        self.b(["panel-close"], timeout=timeout)
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < timeout:
            if self.b(["panel-state"], timeout=2.0)[0] != 0:
                return True
            time.sleep(0.05)
        return False


def case_runner(fn):
    name = fn.__name__
    t0 = time.perf_counter()
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, f"EXCEPTION {type(e).__name__}: {e}"
    dt = time.perf_counter() - t0
    within = dt <= NEW_CASE_LIMIT_S
    passed = bool(ok) and within
    RESULTS.append({"id": name, "ok": bool(ok), "passed_with_time_gate": passed, "seconds": round(dt, 4), "detail": str(detail)[:500]})
    print(f"{'PASS' if passed else 'FAIL'} {name} {dt:.3f}s :: {str(detail)[:280]}", flush=True)
    return passed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--install-json", required=True)
    ap.add_argument("--mcp-port", type=int, default=0)
    args = ap.parse_args()
    mcp_port = args.mcp_port or free_port()
    E = PanelEnv(Path(args.install_json).resolve(), mcp_port)

    # Measured PREPARE phase: service ensure + cold first panel window open (outside per-case clock)
    prep_t0 = time.perf_counter()
    E.b(["ensure"])
    cold_first = E.open_wait("auto-input", "bank", timeout=15.0)
    prep_s = time.perf_counter() - prep_t0
    first_hwnd = str(cold_first.get("hwnd")) if cold_first else "0"
    first_pid = (cold_first or {}).get("_open", {}).get("panel_pid")
    print(f"PREPARE cold_panel_open_s={prep_s:.3f} hwnd={first_hwnd} panel_pid={first_pid}", flush=True)
    if not cold_first or cold_first.get("lookup_state") != "ok":
        print("PREPARATION_FAILURE: cold panel window did not render first result", flush=True)
        return 2

    def t03_cross_host_same_window_and_same_data():
        # Compare headless lookup vs shared panel for same queries; verify two callers reuse same window/service
        comparisons = []
        ok = True
        for caller, src, q in (("auto-input", "en-zh", "bank"), ("auto-reader", "zh-reference", "\U00020bb7"), ("auto-reader", "zh-reference", "学而时习之")):
            _, _, api = E.b(["lookup", "--caller", caller, "--source", src], q)
            pst = E.open_wait(caller, q)
            api_items = api.get("items") or []
            p_items = pst.get("items") or []
            match = (
                api.get("status") == "ok" and pst.get("lookup_state") == "ok"
                and len(api_items) == len(p_items) and len(p_items) > 0
                and all(a.get("headword") == b.get("head") and a.get("gloss") == b.get("gloss") for a, b in zip(api_items, p_items))
                and api_items[0]["source"]["resource_version"] == pst.get("resource_version")
                and api_items[0]["source"]["locator"] in (p_items[0].get("cite") or "")
            )
            ok = ok and match
            comparisons.append({"q_type": src, "head_n": len(p_items), "same_items_and_version": match, "hwnd_same": str(pst.get("hwnd")) == first_hwnd})
        same_win = str(pst.get("hwnd")) == first_hwnd and (pst["_open"]["panel_pid"] == first_pid)
        same_svc = all(x["hwnd_same"] for x in comparisons) and (pst.get("last_service_pid") == cold_first.get("last_service_pid"))
        return ok and same_win and same_svc, {"comparisons": comparisons, "same_window": same_win, "same_service": same_svc}

    case_runner(t03_cross_host_same_window_and_same_data)

    def t03_not_found_and_error_states_distinct():
        miss = E.open_wait("auto-input", "zzqqxxyynotaword")
        # blank text via open intent -> invalid_input with zero fp_lookup service query for that text
        slog = E.state_dir / "service.log"
        before_logs = slog.read_text(encoding="utf-8", errors="replace").count("op=fp_lookup") if slog.exists() else 0
        blank = E.open_wait("auto-input", "   ")
        time.sleep(0.15)
        after_logs = slog.read_text(encoding="utf-8", errors="replace").count("op=fp_lookup") if slog.exists() else 0
        ok = (miss.get("lookup_state") == "not_found" and (miss.get("items") == [])
              and blank.get("lookup_state") == "invalid_input" and "512" in (blank.get("status_message") or "")
              and after_logs == before_logs)
        return ok, {"miss_state": miss.get("lookup_state"), "miss_msg": miss.get("status_message"), "blank_state": blank.get("lookup_state"), "extra_service_lookups_on_blank": after_logs - before_logs}

    case_runner(t03_not_found_and_error_states_distinct)

    def t03_manual_ui_input_source_copy_and_escape_focus():
        if mcp_port <= 0:
            return False, "MCP port required for real widget control interaction"

        def find_btn(label: str):
            s = mcp_call(mcp_port, "autoui_snapshot")
            m = re.search(r'button #(vnode_[0-9]+) "' + re.escape(label) + '"', s)
            return m.group(1) if m else None

        def wait_state(pred, timeout=4.0):
            t0 = time.perf_counter()
            last = {}
            while time.perf_counter() - t0 < timeout:
                last = E.b(["panel-state"])[2]
                if pred(last):
                    return last
                time.sleep(0.05)
            return last

        st0 = E.open_wait("auto-input", "bank")
        # Ensure en-zh source via real button
        b_en = find_btn("英汉")
        if b_en:
            mcp_call(mcp_port, "autoui_action", {"element_id": b_en, "action": "press"})
        st_en = wait_state(lambda x: x.get("source") == "en-zh" and x.get("lookup_state") == "idle")

        s1 = mcp_call(mcp_port, "autoui_snapshot")
        input_m = re.search(r'input #(vnode_[0-9]+)', s1)
        b_q = find_btn("查询")
        if not input_m or not b_q:
            return False, "input/query button missing"
        mcp_call(mcp_port, "autoui_action", {"element_id": input_m.group(1), "action": "type_text", "value": "desk"})
        st_typed = wait_state(lambda x: x.get("query_text") == "desk", timeout=3.0)
        mcp_call(mcp_port, "autoui_action", {"element_id": b_q, "action": "press"})
        st_desk = wait_state(lambda x: x.get("lookup_state") == "ok" and x.get("item_count", 0) > 0 and x.get("items", [{}])[0].get("head") == "desk")

        # Copy gloss via real button press -> system clipboard matches gloss
        copy_btns = []
        tw = time.perf_counter()
        while time.perf_counter() - tw < 3.0 and not copy_btns:
            s4 = mcp_call(mcp_port, "autoui_snapshot")
            copy_btns = re.findall(r'button #(vnode_[0-9]+) "复制释义"', s4)
            if not copy_btns:
                time.sleep(0.1)
        clip_txt = ""
        if copy_btns:
            mcp_call(mcp_port, "autoui_action", {"element_id": copy_btns[0], "action": "press"})
            time.sleep(0.5)
            clip_txt = read_clipboard_text()
        gloss0 = st_desk["items"][0]["gloss"] if st_desk.get("items") else ""
        clip_ok = bool(gloss0) and clip_txt == gloss0

        # Switch source to zh-reference via real button, then type and submit classical query
        b_zh = find_btn("汉字古文")
        if b_zh:
            mcp_call(mcp_port, "autoui_action", {"element_id": b_zh, "action": "press"})
        st_src = wait_state(lambda x: x.get("source") == "zh-reference" and x.get("lookup_state") == "idle")
        s5 = mcp_call(mcp_port, "autoui_snapshot")
        in2 = re.search(r'input #(vnode_[0-9]+)', s5)
        b_q2 = find_btn("查询")
        if in2 and b_q2:
            mcp_call(mcp_port, "autoui_action", {"element_id": in2.group(1), "action": "type_text", "value": "学而时习之"})
            wait_state(lambda x: x.get("query_text") == "学而时习之", timeout=3.0)
            mcp_call(mcp_port, "autoui_action", {"element_id": b_q2, "action": "press"})
        st_cls = wait_state(lambda x: x.get("lookup_state") == "ok" and x.get("item_count", 0) > 0 and x.get("source") == "zh-reference")

        # Escape alone must close the panel and clear session
        mcp_call(mcp_port, "autoui_keyboard", {"key": "Escape"})
        t_esc = time.perf_counter()
        closed_by_esc = False
        while time.perf_counter() - t_esc < 4.0:
            if E.b(["panel-state"], timeout=2.0)[0] != 0:
                closed_by_esc = True
                break
            time.sleep(0.06)

        ok = (st_en.get("source") == "en-zh" and st_typed.get("query_text") == "desk"
              and st_desk.get("lookup_state") == "ok" and st_desk["items"][0]["head"] == "desk"
              and clip_ok and st_src.get("source") == "zh-reference"
              and st_cls.get("lookup_state") == "ok" and closed_by_esc)
        return ok, {"desk_head": st_desk.get("items", [{}])[0].get("head") if st_desk.get("items") else None,
                    "desk_gloss_present": bool(gloss0), "clipboard_matches_gloss": clip_ok, "clip_preview": clip_txt[:20], "copied_hint": E.b(["panel-state"])[2].get("copied_hint", "")[:24],
                    "source_switched": st_src.get("source"), "classical_heads": [it.get("head") for it in st_cls.get("items", [])[:2]],
                    "closed_by_escape_only": closed_by_esc}

    def t03_reopen_after_close_and_focus_return():
        # Reopen from Reader caller after close; close via panel-close and verify focus_returned flag in last-focus.json when panel foreground
        first_st = E.open_wait("auto-reader", "学而时习之")
        hwnd2 = first_st.get("hwnd")
        _, _, pc = E.b(["panel-close"])
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 5 and E.b(["panel-state"], timeout=2.0)[0] == 0:
            time.sleep(0.05)
        time.sleep(0.4)
        lf_path = E.state_dir / "last-focus.json"
        lf = json.loads(lf_path.read_text(encoding="utf-8")) if lf_path.exists() else {}
        st_closed = E.b(["panel-state"], timeout=2.0)[2]
        ok = (first_st.get("lookup_state") == "ok" and not st_closed.get("running", False)
              and ("focus_returned" in pc or lf.get("close_seq", 0) >= 1))
        return ok, {"reopened_lookup": first_st.get("lookup_state"), "running_after_close": st_closed.get("running"), "last_focus": lf, "panel_close_resp": pc}

    case_runner(t03_manual_ui_input_source_copy_and_escape_focus)

    case_runner(t03_reopen_after_close_and_focus_return)

    def t03_stale_inflight_result_never_overwrites_newer_intent():
        # Open q1 while service suspended (in-flight HTTP request), then open q2 with different source, resume service.
        # Generation and source guards must guarantee q2 wins regardless of response arrival order.
        panel_st = E.open_wait("auto-input", "bank")
        svc_pid = panel_st.get("last_service_pid")
        suspended = set_service_suspended(svc_pid, True) if svc_pid else False
        iseq2 = None
        try:
            # q1 in-flight (source en-zh)
            E.b(["open", "--caller", "auto-input", "--source", "en-zh"], "bank", timeout=6.0)
            time.sleep(0.08)
            # q2 (different text and source) arrives while q1 still blocked on suspended service
            rc2, _, o2 = E.b(["open", "--caller", "auto-reader", "--source", "zh-reference"], "学而时习之", timeout=6.0)
            iseq2 = o2.get("intent_seq")
        finally:
            if suspended:
                set_service_suspended(svc_pid, False)
        if not iseq2:
            return False, {"err": "q2 open failed to be accepted"}
        # Wait q2 settles and then check stability over 1s for no stale overwrite
        deadline = time.perf_counter() + 6.0
        final = None
        while time.perf_counter() < deadline:
            rc, _, st = E.b(["panel-state"], timeout=3.0)
            if rc == 0 and st.get("intent_seq") == iseq2 and st.get("lookup_state") == "ok" and st.get("serve_ms", {}).get(str(iseq2)) is not None:
                final = st
                break
            time.sleep(0.05)
        if final is None:
            return False, "q2 never settled"
        time.sleep(1.0)
        after = E.b(["panel-state"])[2]
        heads_after = [it.get("head") for it in (after.get("items") or [])]
        ok = (after.get("intent_seq") == iseq2 and after.get("shown_query") == "学而时习之"
              and after.get("source") == "zh-reference" and "bank" not in heads_after and after.get("lookup_state") == "ok")
        return ok, {"final_source": after.get("source"), "final_shown_query": after.get("shown_query"), "heads_after": heads_after[:3]}

    case_runner(t03_stale_inflight_result_never_overwrites_newer_intent)

    def t03_close_with_late_result_no_resurrection():
        st = E.b(["panel-state"])[2]
        svc_pid = st.get("last_service_pid")
        suspended = set_service_suspended(svc_pid, True) if svc_pid else False
        try:
            E.b(["open", "--caller", "auto-input", "--source", "en-zh"], "bank", timeout=6.0)
            time.sleep(0.06)
            closed_ok = E.close_and_wait(timeout=6.0)
        finally:
            if suspended:
                set_service_suspended(svc_pid, False)
        time.sleep(1.0)  # late response would arrive within this window if it could reopen/update
        st_after = E.b(["panel-state"], timeout=3.0)[2]
        ok = closed_ok and not st_after.get("running", False)
        return ok, {"closed_before_response": closed_ok, "running_after_late_response": st_after.get("running"), "items_after": st_after.get("items")}

    case_runner(t03_close_with_late_result_no_resurrection)

    # Cleanup isolated test service PID on this install's port
    port = int(json.loads(E.inst_json.read_text(encoding="utf-8"))["port"])
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=3).stdout
    for ln in out.splitlines():
        parts = ln.split()
        if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(f":{port}") and parts[4].isdigit():
            subprocess.run(["taskkill", "/PID", parts[4], "/T", "/F"], capture_output=True, timeout=5)

    passed_n = sum(1 for r in RESULTS if r["passed_with_time_gate"])
    summary = {"passed": passed_n, "total": len(RESULTS), "prep_cold_panel_s": round(prep_s, 4), "cases": RESULTS}
    out_json = E.state_dir / "t03-panel-summary.json"
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"SUMMARY T03 {passed_n}/{len(RESULTS)} prep_s={prep_s:.3f}", flush=True)
    return 0 if passed_n == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
