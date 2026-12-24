#!/usr/bin/env python3
"""PLAN-087 T-06 unlocked cross-host joint verification (V-01, V-03 cross-check, V-05).

Requires an unlocked interactive Windows session (refuses cleanly when locked).
Prebuilt artifacts only; no compilers invoked. Shared TSF/Reader setup is timed in
PREPARE; each case including its own Notepad/probe setup and cleanup is <=10.0s.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as w
import json
import subprocess
import sys
import time
import uuid
import winreg
from pathlib import Path

import psutil

u = ctypes.windll.user32
k = ctypes.windll.kernel32

CLS_GUID = "{02E1E367-4389-429E-B13C-483EB5555D37}"
CASE_LIMIT_S = 10.0
PY_KEY_EVENTS = 0
PY_MOUSE_EVENTS = 0
SUM_PROBE_KEY_NON_F24 = 0
SUM_PROBE_MOUSE = 0


def is_unlocked():
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return False
    pid = w.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        pname = psutil.Process(pid.value).name().lower()
    except Exception:
        return False
    buf = ctypes.create_unicode_buffer(128)
    u.GetWindowTextW(hwnd, buf, 128)
    t = buf.value
    return pname != "lockapp.exe" and "锁屏" not in t and "lock screen" not in t.lower()


def listener_pid(port):
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=3).stdout
    suf = f":{port}"
    for ln in out.splitlines():
        parts = ln.split()
        if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(suf) and parts[4].isdigit():
            return int(parts[4])
    return None


def service_pids(service_exe):
    target = __import__("os").path.normcase(__import__("os").path.normpath(str(service_exe)))
    pids = []
    for p in psutil.process_iter(["pid", "exe"]):
        try:
            ep = p.info["exe"]
            if ep and __import__("os").path.normcase(__import__("os").path.normpath(ep)) == target:
                pids.append(p.pid)
        except Exception:
            pass
    return sorted(pids)


class KeyGuard:
    def __init__(self, hwnd):
        self.hwnd = hwnd

    def guard(self):
        if u.GetForegroundWindow() != self.hwnd or not is_unlocked():
            raise RuntimeError("foreground target lost; key emission aborted")

    def down(self, vk):
        global PY_KEY_EVENTS
        self.guard()
        PY_KEY_EVENTS += 1
        u.keybd_event(vk, 0, 0, 0)

    def up(self, vk):
        global PY_KEY_EVENTS
        PY_KEY_EVENTS += 1
        u.keybd_event(vk, 0, 2, 0)

    def release_mods(self):
        for vk in (0x10, 0x11, 0x12):
            try:
                self.up(vk)
            except Exception:
                pass

    def chord(self, mod_vks, key_vk):
        try:
            for vk in mod_vks:
                self.down(vk)
                time.sleep(0.025)
            self.down(key_vk)
            time.sleep(0.025)
            self.up(key_vk)
            for vk in reversed(mod_vks):
                time.sleep(0.02)
                self.up(vk)
            time.sleep(0.03)
        except Exception:
            self.release_mods()
            raise


def focus_win(hwnd):
    for _ in range(8):
        if u.GetForegroundWindow() == hwnd and is_unlocked():
            return True
        cur_tid = k.GetCurrentThreadId()
        fg = u.GetForegroundWindow()
        ft = u.GetWindowThreadProcessId(fg, None) if fg else 0
        tt = u.GetWindowThreadProcessId(hwnd, None)
        a1 = ft != 0 and ft != cur_tid and bool(u.AttachThreadInput(cur_tid, ft, True))
        a2 = tt != 0 and tt != cur_tid and bool(u.AttachThreadInput(cur_tid, tt, True))
        u.ShowWindow(hwnd, 9)
        u.BringWindowToTop(hwnd)
        u.SetForegroundWindow(hwnd)
        if a2:
            u.AttachThreadInput(cur_tid, tt, False)
        if a1:
            u.AttachThreadInput(cur_tid, ft, False)
        time.sleep(0.06)
    return u.GetForegroundWindow() == hwnd and is_unlocked()


def find_main_hwnd_for_pid(pid, timeout_s=4.0):
    deadline = time.monotonic() + timeout_s
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)
    while time.monotonic() < deadline:
        found = []

        def cb(h, l):
            p = w.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid and u.IsWindowVisible(h) and u.GetWindowTextLengthW(h) > 0:
                found.append(h)
                return False
            return True

        u.EnumWindows(CB(cb), 0)
        if found:
            return found[0]
        time.sleep(0.06)
    return None


def set_hkcu_clsid(dll_path):
    key = r"Software\Classes\CLSID" + "\\" + CLS_GUID
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_READ) as k0:
            with winreg.OpenKey(k0, "InprocServer32", 0, winreg.KEY_READ) as k1:
                val = winreg.QueryValueEx(k1, None)[0]
                raise RuntimeError("pre-existing HKCU CLSID override present: " + str(val))
    except FileNotFoundError:
        pass
    inp = key + r"\InprocServer32"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, inp, 0, winreg.KEY_SET_VALUE | winreg.KEY_CREATE_SUB_KEY) as k0:
        winreg.SetValueEx(k0, None, 0, winreg.REG_SZ, str(dll_path))
        winreg.SetValueEx(k0, "ThreadingModel", 0, winreg.REG_SZ, "Apartment")


def clear_hkcu_clsid(expected_dll):
    key = r"Software\Classes\CLSID" + "\\" + CLS_GUID + r"\InprocServer32"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_READ) as k0:
            val = winreg.QueryValueEx(k0, None)[0]
        if val == expected_dll:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
    except FileNotFoundError:
        pass


def panel_state_http_or_cli(broker, install_json):
    p = subprocess.run([str(broker), "panel-state", "--install", str(install_json)],
                       capture_output=True, timeout=4)
    if not p.stdout:
        return None
    try:
        return json.loads(p.stdout.decode("utf-8").strip())
    except Exception:
        return None


def headless_lookup(broker, install_json, text, source):
    p = subprocess.run([str(broker), "lookup", "--caller", "auto-reader", "--source", source,
                        "--install", str(install_json)], input=text.encode("utf-8"),
                       capture_output=True, timeout=8)
    v = json.loads(p.stdout.decode("utf-8").strip())
    for _ in range(3):
        if isinstance(v, str):
            v = json.loads(v)
        else:
            break
    return v


def compare_panel_with_headless(panel_items, hl_items):
    exp_n = min(10, len(hl_items or []))
    assert len(panel_items or []) == exp_n and exp_n > 0, f"panel item count {len(panel_items or [])} vs hl {len(hl_items or [])}"
    for p, h in zip(panel_items, hl_items[:exp_n]):
        assert p["head"] == h["headword"] and p["gloss"] == h["gloss"] and p["entry_id"] == h["entry_id"] and p.get("pos", "") == h.get("pos", ""), (
            f"item mismatch {p.get('head')} vs {h.get('headword')}")
        assert h["source"]["resource_version"] in p.get("cite", ""), f"cite mismatch {p.get('cite')}"


def http_post(port, path, obj, timeout=4.0):
    import urllib.request
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def pct(vals, q):
    s = sorted(vals)
    idx = (len(s) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (idx - lo), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--joint-meta", default="D:/autostack/plan-artifacts/plan-087/joint-install-meta.json")
    ap.add_argument("--joint-probe", default="")
    ap.add_argument("--reader-delivery", default="D:/autostack/plan-artifacts/plan-087/reader-build/ql02-delivery.json")
    ap.add_argument("--reader-repo", default="D:/autostack/.wt/os-087/auto-reader")
    ap.add_argument("--auto-input", default="D:/autostack/auto-input")
    ap.add_argument("--tsf-host-root", default="D:/autostack/plan-artifacts/plan-087/joint-live-tsf")
    ap.add_argument("--work-root", default="D:/autostack/plan-artifacts/plan-087/joint-live-work")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    if not is_unlocked():
        print("SESSION_LOCKED_REFUSING_JOINT_LIVE", flush=True)
        return 3

    jmeta = json.loads(Path(args.joint_meta).read_text(encoding="utf-8"))
    install_json = jmeta["install_json"]
    broker = jmeta["broker"]
    install_doc = jmeta["install_doc"]
    port = int(jmeta["port"])
    install_root = str(Path(install_json).resolve().parent)
    tsf_root = args.tsf_host_root
    work_root = Path(args.work_root)
    work_root.mkdir(parents=True, exist_ok=True)

    rqp = Path(args.auto_input) / "windows/ime/tests/run-quick-lookup.ps1"
    t_prep0 = time.perf_counter()

    # 1. Stage TSF warm on isolated profile pointing at joint release install.
    with open(work_root / "tsf-prepare.log", "w", encoding="utf-8") as f:
        rc_prep = subprocess.run(["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(rqp),
                                  "-Phase", "Prepare", "-Root", tsf_root, "-LookupInstallRoot", install_root],
                                 cwd=str(work_root), stdout=f, stderr=subprocess.STDOUT, timeout=120).returncode
    assert rc_prep == 0, f"TSF Prepare failed; see {work_root}/tsf-prepare.log"
    st = json.loads(Path(tsf_root, "state.json").read_text(encoding="utf-8-sig"))

    # Use the effective install copy prepared by run-quick-lookup.ps1 (isolated panel state
    # dir + non-zero panel_mcp_port, same joint service port/exe/data). Prepare already set
    # HKCU lookup discovery to broker/install_json and HKCU CLSID override to staged TIP.
    install_json = st["install_json"]
    install_doc = json.loads(Path(install_json).read_text(encoding="utf-8-sig"))
    probe_exe = args.joint_probe or st["probe_exe"]

    stage_dir = st["stage"]
    staged_dll = str(Path(stage_dir) / "autoime_ime.dll")
    import os as _os
    np_env = dict(_os.environ)
    np_env.pop("QL_BROKER_EXE", None)
    np_env.pop("QL_LOOKUP_INSTALL", None)
    np_env.pop("QL_USE_PRESPAWN_NP", None)
    np_env.pop("QL_NOTEPAD_PID", None)
    np_env.update(
        QL_TSFT_HOOK_DLL=st["hook_dll"],
        AUTOIME_RIME_USER_DATA_DIR=st["profile"],
        AUTOIME_RESOURCES_DIR=str(Path(stage_dir) / "resources"),
        AUTOIME_SETTINGS_FILE=str(Path(st["profile"]) / "settings.ini"),
        AUTOIME_ENGINE_EXE=str(Path(stage_dir) / "autoime_engine.exe"),
        AUTOIME_RIME_DLL=str(Path(stage_dir) / "rime.dll"),
        AUTOIME_RIME_SHARED_DATA_DIR=str(Path(stage_dir) / "data"),
    )

    # 2. Reader backend + sample book + real engine page in headless Chromium.
    import sys as _s
    rp = Path(args.reader_repo) / "tests/product"
    if str(rp) not in _s.path:
        _s.path.insert(0, str(rp))
    from reading015_harness import Backend, Inputs, get_pw, seed_private_library  # noqa: E402
    from verify_quick_lookup import (  # noqa: E402
        BANK_SENT, ZH_TEXT, find_frame_with, make_sample_epub, open_native_surface, select_snippet,
    )

    inputs = Inputs(args.reader_delivery)
    epub_path = make_sample_epub(inputs["fixtures"]["epub_a"]["path"], work_root / "joint-sample.epub")
    bid_a = inputs["books"]["epub_a"]["book_id"]
    lib_parent = work_root / "libroot"
    if lib_parent.exists():
        import shutil
        shutil.rmtree(lib_parent)
    seed_private_library(inputs.data, lib_parent, only_ids=[bid_a])
    data_root = lib_parent / "library"
    with Backend(inputs, work_root / "backend-import", data_root=data_root) as bp:
        r = bp.post("/api/library/import", path=str(epub_path), author="Reader087", force=False)
        assert r.get("code") == "ok", r
        custom_bid = r["book_id"]
    b = Backend(inputs, work_root / "backend-main", data_root=data_root,
                QL_BROKER_EXE=broker, QL_LOOKUP_INSTALL=install_json).__enter__()
    pw = get_pw()
    browser = pw.chromium.launch(
        executable_path=inputs["chrome"]["path"], headless=True,
        args=["--disable-gpu", "--no-proxy-server", "--disable-background-networking", "--disable-component-update"])
    page = browser.new_page(viewport={"width": 1200, "height": 820})
    page.set_default_timeout(3000)
    open_native_surface(page, b, custom_bid)
    fr = find_frame_with(page, BANK_SENT, timeout_s=4.0)

    prep_s = round(time.perf_counter() - t_prep0, 3)
    print(f"PREPARE seconds={prep_s}", flush=True)
    results = []

    out_path = Path(args.out_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def run_case(cid, fn):
        t0 = time.perf_counter()
        ok, detail = False, ""
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, f"{type(e).__name__}: {e}"
        sec = round(time.perf_counter() - t0, 4)
        ext_rustc_end = sum(1 for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "rustc.exe")
        r = {"id": cid, "ok": bool(ok) and sec <= CASE_LIMIT_S, "body_ok": bool(ok),
             "seconds": sec, "external_rustc_processes_at_case_end": ext_rustc_end, "detail": detail}
        results.append(r)
        print(("PASS " if r["ok"] else "FAIL ") + f"{cid} {sec:.3f}s " + ("" if r["ok"] else json.dumps(detail, ensure_ascii=False)[:500]), flush=True)
        out_path.write_text(json.dumps({"partial": True, "prep_seconds": prep_s, "cases": results, "python_key_events": PY_KEY_EVENTS, "python_mouse_events": PY_MOUSE_EVENTS, "sum_probe_key_non_f24": SUM_PROBE_KEY_NON_F24, "sum_probe_mouse": SUM_PROBE_MOUSE}, ensure_ascii=False, indent=2), encoding="utf-8")

    def run_joint_probe(mode, extra_env=None, timeout_s=11.5):
        oj = work_root / f"{mode}-{uuid.uuid4().hex[:8]}.json"
        env = dict(np_env)
        if extra_env:
            env.update(extra_env)
        p = subprocess.run([probe_exe, mode, broker, install_json, stage_dir, str(oj)],
                           cwd=str(work_root), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           creationflags=0x08000000, timeout=timeout_s)
        if not oj.exists():
            raise AssertionError(f"joint probe {mode} no json rc={p.returncode} out={p.stdout[-200:]!r}")
        global SUM_PROBE_KEY_NON_F24, SUM_PROBE_MOUSE
        res = json.loads(oj.read_text(encoding="utf-8"))
        SUM_PROBE_KEY_NON_F24 += int(res.get("keys_sent_non_f24") or 0)
        SUM_PROBE_MOUSE += int(res.get("mouse_sent") or 0)
        if not res.get("ok") or res.get("elapsed_ms", 99999) > 10000:
            bad = [c for c in res.get("checks", []) if not c.get("ok")]
            raise AssertionError(f"joint probe {mode} failed elapsed_ms={res.get('elapsed_ms')} bad={bad} out={p.stdout[-160:]!r}")
        return res

    def reader_shortcut_select(text, source_expected=None, timeout=5.0):
        fr_use = find_section_containing(text)
        st_pre = panel_state_http_or_cli(broker, install_json)
        i0 = st_pre.get("intent_seq", 0) if st_pre else 0
        select_snippet(fr_use, text)
        page.keyboard.press("Control+Shift+L")
        last = None
        dl = time.monotonic() + timeout
        while time.monotonic() < dl:
            last = panel_state_http_or_cli(broker, install_json)
            lr = page.evaluate("() => window.__readerLookup && window.__readerLookup.lastResult")
            if last and last.get("lookup_state") == "ok" and last.get("shown_query") == text and last.get("intent_seq", 0) > i0:
                if lr and lr.get("ok"):
                    if source_expected is None or last.get("source") == source_expected:
                        return last, lr
            time.sleep(0.05)
        return last, page.evaluate("() => window.__readerLookup && window.__readerLookup.lastResult")

    def find_section_containing(text):
        target = text
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            for f in page.frames:
                try:
                    if f.evaluate("(s) => { const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) { if (n.textContent.includes(s)) return true; } return false; }", target):
                        return f
                except Exception:
                    pass
            page.wait_for_timeout(50)
        raise AssertionError("section frame with target text not found: " + text)

    def cross_case(probe_mode, query, src_exp):
        res_np = run_joint_probe(probe_mode)
        np_s = res_np["snapshots"][0]
        assert np_s["lookup_state"] == "ok" and np_s["body_unchanged"] and np_s["source"] == src_exp, np_s["lookup_state"]
        r_st, lr = reader_shortcut_select(query, src_exp)
        assert lr.get("ok"), lr
        np_items = np_s["items"] or []
        r_items = r_st.get("items") or []
        hl = headless_lookup(broker, install_json, query, src_exp)
        assert hl.get("status") == "ok", hl.get("status")
        compare_panel_with_headless(r_items, hl.get("items"))
        compare_panel_with_headless(np_items, hl.get("items"))
        same_items = all(a["head"] == b_["head"] and a["gloss"] == b_["gloss"] for a, b_ in zip(np_items, r_items)) and len(np_items) == len(r_items)
        same_hwnd = int(np_s["hwnd"]) == int(r_st["hwnd"]) and int(np_s["hwnd"]) != 0
        same_svc = np_s["last_service_pid"] == r_st.get("last_service_pid") and np_s["last_service_pid"] == service_pids(install_doc["service_exe"])[0]
        ok = same_items and same_hwnd and same_svc and np_s["resource_version"] == r_st.get("resource_version")
        return ok, {"same_hwnd": same_hwnd, "same_service_pid": same_svc, "same_items": same_items,
                    "resource_version": r_st.get("resource_version"), "item_count": len(r_items),
                    "notepad_panel_hwnd": int(np_s["hwnd"]), "reader_panel_hwnd": int(r_st["hwnd"])}

    run_case("t06_v01_bank_cross_host_same_window_items", lambda: cross_case("joint-a", "bank", "en-zh"))
    run_case("t06_v01_classical_cross_host_same_window_items", lambda: cross_case("joint-zh", "学而时习之", "zh-reference"))

    def c3_rare_escape():
        res_np = run_joint_probe("joint-rare")
        np_s = res_np["snapshots"][0]
        assert np_s["lookup_state"] == "ok" and res_np.get("escape_ok") and res_np.get("escape_closed")
        r_st, lr = reader_shortcut_select("𠮷", "zh-reference")
        assert lr.get("ok"), lr
        hl = headless_lookup(broker, install_json, "𠮷", "zh-reference")
        compare_panel_with_headless(np_s["items"], hl.get("items"))
        compare_panel_with_headless(r_st["items"], hl.get("items"))
        same_items = len(np_s["items"]) == len(r_st["items"]) and all(
            a["head"] == b_["head"] and a["gloss"] == b_["gloss"] for a, b_ in zip(np_s["items"], r_st["items"]))
        same_svc = np_s["last_service_pid"] == r_st.get("last_service_pid")
        ok = same_items and same_svc and np_s["resource_version"] == r_st.get("resource_version")
        return ok, {"notepad_escape_focus_returned": True, "escape_panel_closed": True, "same_items": same_items,
                    "same_service_pid_across_close_reopen": same_svc, "resource_version": r_st.get("resource_version")}

    run_case("t06_v01_rare_char_and_escape_focus_return", c3_rare_escape)

    # Pre-case Reader selection prep only (measured separately; Notepad spawned inside
    # probe and synchronized by file barrier inside the <=10s case itself).
    t_c5prep0 = time.perf_counter()
    select_snippet(find_section_containing("bank"), "bank")
    c5_host_prep_s = round(time.perf_counter() - t_c5prep0, 3)
    print(f"C5_HOST_PREP seconds={c5_host_prep_s}", flush=True)
    sync_c5 = work_root / f"c5-sync-{uuid.uuid4().hex[:8]}"

    def c5_dual_host_cold_concurrent():
        np_fired_pid = None
        proc_np = None
        try:
            sync_c5.mkdir(parents=True, exist_ok=True)
            for f in sync_c5.iterdir():
                try:
                    f.unlink()
                except Exception:
                    pass
            # True cold state: panel closed, lookup service killed; Reader selection preselected.
            subprocess.run([broker, "panel-close", "--install", install_json], capture_output=True, timeout=4)
            for sp in service_pids(install_doc["service_exe"]):
                subprocess.run(["taskkill", "/PID", str(sp), "/T", "/F"], capture_output=True, timeout=3)
            dl = time.monotonic() + 2.5
            while time.monotonic() < dl and service_pids(install_doc["service_exe"]):
                time.sleep(0.04)
            assert not service_pids(install_doc["service_exe"]) and listener_pid(port) is None, "service not cold before concurrent trigger"

            oj_np = sync_c5 / "np-concurrent-result.json"
            env_np = dict(np_env)
            env_np["QL_JOINT_SYNC_DIR"] = str(sync_c5)
            with open(sync_c5 / "np-probe.stdout", "wb") as out_f:
                proc_np = subprocess.Popen([probe_exe, "joint-concurrent-fire", broker, install_json, stage_dir, str(oj_np)],
                                           cwd=str(work_root), env=env_np, stdout=out_f, stderr=subprocess.STDOUT)

            # Wait for Notepad TIP + selection ready signal from probe
            ready_f = sync_c5 / "np-ready.flag"
            t_ready = time.monotonic() + 4.0
            while time.monotonic() < t_ready and not ready_f.exists():
                time.sleep(0.01)
            assert ready_f.exists(), "Notepad concurrent-ready flag missing"
            np_fired_pid = int(ready_f.read_text(encoding="utf-8").split()[1])

            # Simultaneous release: worker releases file barrier for TSF trigger; main fires Reader CDP shortcut.
            (sync_c5 / "np-fire.go").write_text("go", encoding="utf-8")
            page.keyboard.press("Control+Shift+L")
            proc_np.wait(timeout=6.0)

            last = None
            dl = time.monotonic() + 4.5
            while time.monotonic() < dl:
                last = panel_state_http_or_cli(broker, install_json)
                if last and last.get("panel_open") and last.get("lookup_state") == "ok" and last.get("last_service_pid"):
                    break
                time.sleep(0.04)
            pids_after = service_pids(install_doc["service_exe"])
            lp = listener_pid(port)
            lr = page.evaluate("() => window.__readerLookup && window.__readerLookup.lastResult")
            last = last or {}
            fired_info = (sync_c5 / "np-fired.flag").read_text(encoding="utf-8") if (sync_c5 / "np-fired.flag").exists() else "missing"
            same_pid_ok = len(pids_after) == 1 and lp in pids_after and last.get("last_service_pid") == pids_after[0]
            rv_ok = bool(last.get("resource_version")) and last.get("resource_version") == install_doc["resource_versions"][last.get("source")]
            ok = same_pid_ok and rv_ok and last.get("lookup_state") == "ok"
            return ok, {"service_processes": pids_after, "listener_pid": lp, "panel_service_pid": last.get("last_service_pid"),
                        "shown_head_count": last.get("item_count"), "reader_spawn_ok": (lr or {}).get("ok"),
                        "notepad_fire_info": fired_info,
                        "resource_version_match": bool(rv_ok), "single_service_instance": len(pids_after) == 1}
        finally:
            if np_fired_pid:
                subprocess.run(["taskkill", "/PID", str(np_fired_pid), "/T", "/F"], capture_output=True)
            if proc_np is not None and proc_np.poll() is None:
                proc_np.kill()

    run_case("t06_v05_dual_host_cold_concurrent_single_service", c5_dual_host_cold_concurrent)

    def c6_30hot_visible_serve_and_draw():
        subprocess.run([broker, "open", "--caller", "auto-reader", "--install", install_json],
                       input=b"bank", capture_output=True, timeout=4.0)
        dl0 = time.monotonic() + 3.0
        while time.monotonic() < dl0:
            s0 = panel_state_http_or_cli(broker, install_json)
            if s0 and s0.get("panel_open") and s0.get("hwnd") and str(s0.get("hwnd")) != "0":
                break
            time.sleep(0.05)
        marker = json.loads(Path(install_doc["state_dir"], "panel-host.json").read_text(encoding="utf-8"))
        cport, token = int(marker["port"]), marker["token"]
        words = ["bank", "water", "book", "time", "light", "music", "river", "apple", "school", "bridge"]
        serves, draws, full_ext = [], [], []
        for i in range(30):
            wtext = words[i % len(words)]
            t_ext0 = time.perf_counter()
            t0_ms = int(time.time() * 1000)
            po = subprocess.run([broker, "open", "--caller", "auto-reader", "--t0-ms", str(t0_ms),
                                 "--install", install_json], input=wtext.encode("utf-8"),
                                capture_output=True, timeout=4.0)
            rj = json.loads(po.stdout.decode("utf-8").strip())
            iseq = int(rj.get("intent_seq") or 0)
            assert rj.get("ok") and iseq > 0, f"broker open failed at {i}: {po.stdout[:120]!r}"
            gs = gd = None
            ext_ms = None
            dl = time.monotonic() + 1.5
            while time.monotonic() < dl:
                st = http_post(cport, "/state", {"token": token}, timeout=2.0)
                if st.get("intent_seq") == iseq and st.get("lookup_state") == "ok" and st.get("shown_query") == wtext:
                    sm = st.get("serve_ms") or {}
                    dm = st.get("draw_ms") or {}
                    if ext_ms is None:
                        ext_ms = round((time.perf_counter() - t_ext0) * 1000.0, 2)
                    if str(iseq) in sm:
                        gs = float(sm[str(iseq)])
                    if str(iseq) in dm:
                        gd = float(dm[str(iseq)])
                    if gs is not None:
                        break
                time.sleep(0.01)
            assert gs is not None, f"serve_ms missing at {i}"
            serves.append(gs)
            full_ext.append(ext_ms or 0)
            if gd is not None:
                draws.append(gd)
        sp95 = pct(serves, 0.95)
        dp95 = pct(draws, 0.95) if draws else None
        # Confirm widget rendered tree (AURA Snapshot v2 rendered) shows last head and citation.
        import urllib.request as _ur
        last_word = words[29 % len(words)]
        t_snap0 = time.perf_counter()
        snap_has_last = False
        opener = _ur.build_opener(_ur.ProxyHandler({}))
        snap_err = None
        while time.perf_counter() - t_snap0 < 1.5:
            try:
                mbody = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                    "params": {"name": "autoui_snapshot", "arguments": {}}}).encode("utf-8")
                mreq = _ur.Request(f"http://127.0.0.1:{install_doc['panel_mcp_port']}/mcp", data=mbody,
                                   headers={"Content-Type": "application/json"})
                with opener.open(mreq, timeout=2.0) as mresp:
                    md = json.loads(mresp.read().decode("utf-8"))
                snap_txt = "".join(x.get("text", "") for x in md.get("result", {}).get("content", []) if x.get("type") == "text")
                if last_word in snap_txt and "ecdict:" in snap_txt and snap_txt.startswith("AURA Snapshot v2 (rendered)"):
                    snap_has_last = True
                    break
            except Exception as e:
                snap_err = f"{type(e).__name__}"
            time.sleep(0.04)
        snap_wait_ms = round((time.perf_counter() - t_snap0) * 1000.0, 2)
        ok = sp95 <= 250.0 and len(serves) == 30 and snap_has_last
        return ok, {"path": "ql-broker open (t0 at caller open time) -> widget /state poll settled serve_ms (T-01 frozen metric)",
                    "frozen_metric": "serve_ms", "serve_p50_ms": pct(serves, 0.5), "serve_p95_ms": sp95, "serve_max_ms": max(serves),
                    "sample_count": len(serves), "widget_rendered_snapshot_ok": snap_has_last, "widget_snapshot_last_poll_ms": snap_wait_ms, "snapshot_err": snap_err,
                    "widget_drawn_field_count": len(draws), "widget_drawn_field_note": "app.at widget syncs via /state polling and does not emit /ui drawn; T-01 frozen metric is serve_ms",
                    "full_open_to_state_ms_p50": pct(full_ext, 0.5), "full_open_to_state_ms_p95": pct(full_ext, 0.95),
                    "budget_p95_ms": 250, "window_visible_session": True}

    run_case("t06_v05_30hot_visible_serve_ms_percentiles", c6_30hot_visible_serve_and_draw)

    # CLEANUP
    t_cl0 = time.perf_counter()
    try:
        subprocess.run([broker, "panel-close", "--install", install_json], capture_output=True, timeout=8)
    except Exception:
        pass
    clear_hkcu_clsid(staged_dll)
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if (p.info["name"] or "").lower() == "notepad.exe" and ("ql-joint-" in " ".join(p.info["cmdline"] or []) or "joint-cold-" in " ".join(p.info["cmdline"] or [])):
                p.kill()
        except Exception:
            pass
    try:
        browser.close()
    except Exception:
        pass
    try:
        b.__exit__(None, None, None)
    except Exception:
        pass
    with open(work_root / "tsf-cleanup.log", "w", encoding="utf-8") as f:
        subprocess.run(["pwsh", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(rqp),
                        "-Phase", "Cleanup", "-Root", tsf_root, "-LookupInstallRoot", install_root],
                       cwd=str(work_root), stdout=f, stderr=subprocess.STDOUT, timeout=30)
    cleanup_s = round(time.perf_counter() - t_cl0, 3)
    hkcu_left = False
    try:
        winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\CLSID" + "\\" + CLS_GUID)
        hkcu_left = True
    except FileNotFoundError:
        pass

    passed = sum(1 for r in results if r["ok"])
    import hashlib as _hashlib
    summary = {
        "suite": "verify_quick_lookup_joint_live",
        "broker_bin_sha256": _hashlib.sha256(Path(broker).read_bytes()).hexdigest(),
        "passed": passed, "total": len(results),
        "all_passed": passed == len(results) and not hkcu_left,
        "prep_seconds": prep_s, "c5_host_prep_seconds": c5_host_prep_s, "cleanup_seconds": cleanup_s, "hkcu_clsid_left": hkcu_left,
        "probe_exe": probe_exe, "hook_dll": st.get("hook_dll"), "install_json": install_json,
        "tsf_simulation_trigger": True, "panel_escape_via_mcp": True,
        "python_key_events": PY_KEY_EVENTS, "python_mouse_events": PY_MOUSE_EVENTS,
        "sum_probe_key_non_f24": SUM_PROBE_KEY_NON_F24, "sum_probe_mouse": SUM_PROBE_MOUSE,
        "cases": results,
    }
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"SUMMARY T06_JOINT_LIVE {passed}/{len(results)} all_ok={summary['all_passed']}", flush=True)
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
