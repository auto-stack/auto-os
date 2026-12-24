#!/usr/bin/env python3
"""PLAN-087 T-06 non-hardware release verification (V-02, V-04, V-05 cold/hot/assembly).

Consumes prebuilt ql-broker and AutoLookup release bundle only; never compiles.
Every case (including its own setup and cleanup) is timed and gated <=10.0s.
Shared install and hot-panel warm are explicit PREPARE phases timed separately.
Credentials and control tokens are read in memory only and never logged.
"""
from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import winreg
from pathlib import Path

NEW_CASE_LIMIT_S = 10.0


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def http_post(port: int, path: str, obj: dict | None, timeout: float = 4.0) -> tuple[int, dict]:
    data = json.dumps(obj or {}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        with resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        code = e.code
        raw = e.read().decode("utf-8", "replace")
        try:
            v = json.loads(raw)
            for _ in range(3):
                if isinstance(v, str):
                    v = json.loads(v)
                else:
                    break
            return code, v if isinstance(v, dict) else {}
        except Exception:
            return code, {"_raw": raw[:200]}
    except Exception:
        return 0, {}
    try:
        v = json.loads(raw)
        for _ in range(3):
            if isinstance(v, str):
                v = json.loads(v)
            else:
                break
        return 200, v if isinstance(v, dict) else {}
    except Exception:
        return 200, {"_raw": raw[:200]}


def http_get(port: int, path: str, timeout: float = 3.0) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except Exception:
        return 0, {}


def pct(vals: list[float], q: float) -> float:
    s = sorted(vals)
    if not s:
        return 0.0
    idx = (len(s) - 1) * q
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (idx - lo), 2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker-bin", required=True)
    ap.add_argument("--bundle", default="D:/autostack/auto-lookup/build/release-bundle")
    ap.add_argument("--install-root", default="D:/autostack/plan-artifacts/plan-087/joint-install")
    ap.add_argument("--work-root", default="D:/autostack/plan-artifacts/plan-087/release-non-tsf")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--autoui-driver", default="D:/autostack/plan-artifacts/plan-087/t02-tools/autoui_daemon_driver.exe")
    ap.add_argument("--out-json", default="")
    args = ap.parse_args()

    broker_bin = Path(args.broker_bin).resolve()
    install_root = Path(args.install_root).resolve()
    work_root = Path(args.work_root).resolve()

    # Clean only processes belonging to this dedicated install root before reinstall.
    import psutil
    for p in psutil.process_iter(["pid", "name", "exe", "cmdline"]):
        try:
            exe = p.info["exe"] or ""
            nm = (p.info["name"] or "").lower()
            cmd = " ".join(p.info["cmdline"] or [])
            if exe.lower().startswith(str(install_root).lower()):
                p.kill()
            elif nm in ("ql-broker.exe", "auto-ui-tool.exe") and str(install_root) in cmd:
                p.kill()
        except Exception:
            pass
    time.sleep(0.5)
    if install_root.exists():
        shutil.rmtree(install_root)
    install_root.parent.mkdir(parents=True, exist_ok=True)
    if work_root.exists():
        shutil.rmtree(work_root)
    work_root.mkdir(parents=True, exist_ok=True)

    t_prep0 = time.perf_counter()
    inst_r = subprocess.run([
        sys.executable, "-B", str(Path(__file__).resolve().parents[1] / "lookup_install.py"), "install",
        "--install-root", str(install_root), "--bundle", args.bundle, "--broker-bin", str(broker_bin),
        "--port", str(args.port), "--with-test-principals",
    ], capture_output=True, text=True, timeout=60)
    if inst_r.returncode != 0:
        raise SystemExit("install failed: " + inst_r.stdout[-300:] + inst_r.stderr[-300:])
    inst_json = install_root / "install.json"
    install_doc = json.loads(inst_json.read_text(encoding="utf-8"))
    broker = install_root / "bin" / "ql-broker.exe"
    policy_path = Path(install_doc["policy_path"])
    port = args.port
    logs = work_root / "logs"
    logs.mkdir(exist_ok=True)

    # Clean shared data identity cross-check values.
    bm = json.loads((Path(install_doc["bundle_root"]) / "bundle-manifest.json").read_text(encoding="utf-8"))

    bseq = 0

    def rb(args_list, text=None, timeout=8.0):
        nonlocal bseq
        bseq += 1
        lf_path = logs / f"b{bseq}.log"
        t0 = time.perf_counter()
        with lf_path.open("w", encoding="utf-8") as lf:
            p = subprocess.Popen([str(broker)] + args_list + ["--install", str(inst_json)],
                                 stdin=subprocess.PIPE if text is not None else subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=lf)
            out, _ = p.communicate(input=text.encode("utf-8") if text is not None else None, timeout=timeout)
        ms = (time.perf_counter() - t0) * 1000.0
        try:
            obj = json.loads(out.decode("utf-8").strip())
        except Exception:
            obj = {"_raw": out.decode("utf-8", "replace")[:200]}
        return p.returncode, round(ms, 2), obj

    def listener_pid() -> int | None:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=3).stdout
        suffix = f":{port}"
        for ln in out.splitlines():
            parts = ln.split()
            if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(suffix) and parts[4].isdigit():
                return int(parts[4])
        return None

    def kill_service():
        pid = listener_pid()
        if pid:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=5)
        t0 = time.monotonic()
        while time.monotonic() - t0 < 4 and listener_pid() is not None:
            time.sleep(0.05)

    def panel_close():
        rb(["panel-close"])

    def run_autoui(consumer: str):
        outf = work_root / f"autoui-{consumer}-{time.time_ns()}.out"
        sf = work_root / f"autoui-{consumer}.stderr"
        t0 = time.perf_counter()
        with sf.open("w", encoding="utf-8") as f:
            p = subprocess.Popen([args.autoui_driver, str(install_root / "apps-manifest-root"),
                                  "auto-lookup", consumer, str(outf)], stdout=f, stderr=f)
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline and not outf.exists():
                time.sleep(0.02)
            if p.poll() is None:
                p.kill()
        ms = (time.perf_counter() - t0) * 1000.0
        txt = outf.read_text(encoding="utf-8") if outf.exists() else "NO_OUTPUT"
        outf.unlink(missing_ok=True)
        return round(ms, 2), txt

    # Explicit PREPARE: ensure bundle staged and service verified once.
    rc_v, _, vj = rb(["verify-install"])
    assert rc_v == 0 and vj.get("ok") is True, vj
    rc_e, ms_e, ej = rb(["ensure"])
    assert rc_e == 0 and ej.get("ok"), ej
    prep_s = round(time.perf_counter() - t_prep0, 3)
    print(f"PREPARE seconds={prep_s} ensure_ms={ms_e}", flush=True)

    results = []

    def case(cid, fn):
        t0 = time.perf_counter()
        ok, detail = False, ""
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, f"{type(e).__name__}: {e}"
        sec = round(time.perf_counter() - t0, 4)
        r = {"id": cid, "ok": bool(ok) and sec <= NEW_CASE_LIMIT_S, "body_ok": bool(ok),
             "seconds": sec, "detail": detail}
        results.append(r)
        print(("PASS " if r["ok"] else "FAIL ") + f"{cid} {sec:.3f}s " + ("" if r["ok"] else json.dumps(detail, ensure_ascii=False)), flush=True)
        out_tmp = Path(args.out_json) if args.out_json else work_root / "t06-non-tsf-summary.json"
        out_tmp.parent.mkdir(parents=True, exist_ok=True)
        out_tmp.write_text(json.dumps({"partial": True, "cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")

    # C1: desktop-manifest strict hosting shares identity with standalone service; desktop absent.
    def c1_desktop_assembly():
        # Direction 1: cold port -> AutoUI desktop assembly spawns managed instance; broker reuses same PID.
        panel_close()
        kill_service()
        ms_r, r = run_autoui("018-book-reader")
        ms_i, i = run_autoui("auto-input")
        _, u = run_autoui("unknown-app")
        import re
        pid_r = re.findall(r"AUTO_LOOKUP_DAEMON_PID=(\d+)", r)
        pid_i = re.findall(r"AUTO_LOOKUP_DAEMON_PID=(\d+)", i)
        lp = listener_pid()
        rc_e, ms_e, j_e = rb(["ensure"])
        # Direction 2: broker-spawned (no AutoUI instance marker) instance -> AutoUI strict_identity refuses without killing occupant.
        kill_service()
        rc_be, _, j_be = rb(["ensure"])
        pid_broker = listener_pid()
        _, i2 = run_autoui("auto-input")
        broker_still_pid = listener_pid()

        manifest = json.loads((Path(os.getcwd()) / "apps.manifest").read_text(encoding="utf-8"))
        entries = manifest["apps"] if isinstance(manifest, dict) and "apps" in manifest else manifest
        entry = next(e for e in entries if e.get("id") == "auto-lookup")
        dm = entry["daemon"]
        out_ps = subprocess.run(["tasklist", "/FI", "IMAGENAME eq ui-desktop.exe", "/NH"], capture_output=True, text=True).stdout
        desktop_absent = "ui-desktop.exe" not in out_ps.lower()
        ok = ("verified=1" in r and "verified=1" in i and "principal=auto-reader" in r and "principal=auto-input" in i
              and u.startswith("INVALID|") and len(pid_r) == 1 and pid_r == pid_i
              and int(pid_r[0]) == lp and lp is not None and j_e.get("pid") == lp and not j_e.get("spawned")
              and i2.startswith("INVALID|") and broker_still_pid == pid_broker and pid_broker is not None
              and dm.get("strict_identity") is True and dm.get("health_interface") == "quick-lookup.fpack/1"
              and set(dm["host"]["consumer_credentials"].keys()) >= {"auto-input", "018-book-reader"}
              and desktop_absent)
        return ok, {"autoui_managed_pid": lp, "autoui_pids": pid_r, "broker_reused_autoui_pid": j_e.get("pid") == lp,
                    "broker_unmarked_rejected_by_autoui": i2.startswith("INVALID|"),
                    "broker_occupant_preserved": broker_still_pid == pid_broker,
                    "unknown_rejected": u.startswith("INVALID|"), "desktop_absent": desktop_absent,
                    "autoui_ms": [ms_r, ms_i]}

    # C2: bundle/data digests, licenses, provenance version and loopback-only.
    def c2_bundle_offline_provenance():
        rb(["ensure"])
        rc, _, vj = rb(["verify-install"])
        bm_ok = True
        for rel, meta in bm["files"].items():
            p = Path(install_doc["bundle_root"]) / rel
            if not p.is_file() or sha256_file(p) != meta["sha256"]:
                bm_ok = False
        lic_files = ["ECDICT-LICENSE.txt", "UNICODE-LICENSE-V3.txt", "THIRD-PARTY-NOTICES.txt"]
        lic_ok = all((Path(install_doc["bundle_root"]) / "licenses" / f).is_file()
                     and (Path(install_doc["bundle_root"]) / "licenses" / f).stat().st_size > 100 for f in lic_files)
        data_sha_ok = all(sha256_file(Path(install_doc["data_dir"]) / f) == install_doc["data_sha256"][k]
                          for k, f in (("en-zh", "en-zh.sqlite"), ("zh-reference", "zh-reference.sqlite")))
        _, _, cap = rb(["capabilities", "--caller", "auto-reader"])
        exp_ver = [bm["indexes"]["en-zh.sqlite"]["resource_version"], bm["indexes"]["zh-reference.sqlite"]["resource_version"]]
        ver_ok = sorted(cap.get("resource_versions") or []) == sorted(exp_ver)
        spid = listener_pid()
        net = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=4).stdout
        non_loop = []
        for ln in net.splitlines():
            parts = ln.split()
            if len(parts) >= 5 and parts[-1].isdigit() and int(parts[-1]) == spid:
                rem = parts[2]
                host = rem.rsplit(":", 1)[0] if ":" in rem else rem
                if host not in ("127.0.0.1", "0.0.0.0", "::", "[::]", "[::1]"):
                    non_loop.append(rem)
        # Panel provenance version on real open.
        _, _, jo = rb(["open", "--caller", "auto-reader"], "bank", timeout=12.0)
        st = None
        dl = time.monotonic() + 4.0
        while time.monotonic() < dl:
            _, _, ps = rb(["panel-state"])
            if ps.get("lookup_state") == "ok" and ps.get("shown_query") == "bank":
                st = ps
                break
            time.sleep(0.08)
        prov_ok = bool(st and st.get("resource_version") == bm["indexes"]["en-zh.sqlite"]["resource_version"]
                       and st["items"] and bm["indexes"]["en-zh.sqlite"]["resource_version"] in st["items"][0].get("cite", ""))
        ok = rc == 0 and vj.get("ok") and bm_ok and lic_ok and data_sha_ok and ver_ok and not non_loop and prov_ok
        return ok, {"bundle_files_verified": len(bm["files"]), "bm_ok": bm_ok, "licenses": lic_ok,
                    "data_sha_ok": data_sha_ok, "cap_versions_match": ver_ok, "non_loopback_conns": non_loop,
                    "panel_resource_version": st.get("resource_version") if st else None, "provenance_ok": prov_ok}

    # C3: query semantics matrix and single-source missing isolation.
    def c3_matrix_and_fault():
        rb(["ensure"])
        _, _, bank = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank")
        _, _, bank_up = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "BANK")
        _, _, classic = rb(["lookup", "--caller", "auto-input", "--source", "zh-reference"], "学而时习之")
        _, _, rare = rb(["lookup", "--caller", "auto-reader", "--source", "zh-reference"], "𠮷")
        _, _, miss = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "zzqqxxyynotaword")
        _, _, blank = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "　 ")
        _, _, b512 = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "a" * 512)
        _, _, b513 = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "a" * 513)
        db = Path(install_doc["data_dir"]) / "en-zh.sqlite"
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        lrow = con.execute("SELECT form_key FROM lemmas LIMIT 1").fetchone()
        con.close()
        _, _, lj = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], lrow[0]) if lrow else (0, 0, {})
        lemma_ok = bool(lj.get("status") == "ok" and any(it.get("lemma_tag") for it in lj.get("items", [])))

        data_dir = Path(install_doc["data_dir"])
        zh_f = data_dir / "zh-reference.sqlite"
        bak = data_dir / "zh-reference.sqlite.t06bak"
        os.replace(zh_f, bak)
        try:
            _, _, z_miss = rb(["lookup", "--caller", "auto-input", "--source", "zh-reference"], "学而时习之")
            _, _, e_ok = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank")
        finally:
            os.replace(bak, zh_f)
        _, _, z_back = rb(["lookup", "--caller", "auto-input", "--source", "zh-reference"], "学而时习之")
        ver_e = bank["items"][0]["source"]["resource_version"] if bank.get("items") else None
        ver_z = classic["items"][0]["source"]["resource_version"] if classic.get("items") else None
        ok = (bank.get("status") == "ok" and bank_up.get("status") == "ok" and classic.get("status") == "ok"
              and rare.get("status") == "ok" and miss.get("status") == "not_found" and miss.get("items") == []
              and blank.get("status") == "invalid_input" and b512.get("status") in ("ok", "not_found")
              and b513.get("status") == "invalid_input" and lemma_ok
              and z_miss.get("status") == "source_unavailable" and e_ok.get("status") == "ok"
              and z_back.get("status") == "ok"
              and ver_e == install_doc["resource_versions"]["en-zh"]
              and ver_z == install_doc["resource_versions"]["zh-reference"])
        return ok, {"bank": bank.get("status"), "BANK": bank_up.get("status"), "classic": classic.get("status"),
                    "rare": rare.get("status"), "miss": miss.get("status"), "blank": blank.get("status"),
                    "b512": b512.get("status"), "b513": b513.get("status"), "lemma_ok": lemma_ok,
                    "zh_missing": z_miss.get("status"), "en_during_zh_missing": e_ok.get("status"), "zh_restored": z_back.get("status")}

    # C4: broker + direct low-level auth / version / principal / scope.
    def c4_auth_matrix():
        rb(["ensure"])
        _, _, good_i = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank")
        _, _, good_r = rb(["lookup", "--caller", "auto-reader", "--source", "zh-reference"], "学而时习之")
        _, _, unk_b = rb(["lookup", "--caller", "not-in-policy", "--source", "en-zh"], "bank")
        _, _, caponly_b = rb(["lookup", "--caller", "lookup-cap-only", "--source", "en-zh"], "bank")
        _, _, scope_b = rb(["lookup", "--caller", "lookup-en-only", "--source", "zh-reference"], "学而时习之")
        _, _, ver_b = rb(["lookup", "--caller", "auto-reader", "--source", "en-zh", "--version", "quick-lookup.fpack/2"], "bank")
        pol = json.loads(policy_path.read_text(encoding="utf-8"))
        cred_r = next(e["cred"] for e in pol["entries"] if e["principal"] == "auto-reader")
        cred_cap = next(e["cred"] for e in pol["entries"] if e["principal"] == "lookup-cap-only")
        _, d_ok = http_post(port, "/api/fp/v1/lookup", {"cred": cred_r, "version": "quick-lookup.fpack/1", "request_id": "q1", "source": "en-zh", "text": "bank"})
        code_nc, d_nc = http_post(port, "/api/fp/v1/lookup", {"version": "quick-lookup.fpack/1", "request_id": "q2", "source": "en-zh", "text": "bank"})
        _, d_empty = http_post(port, "/api/fp/v1/lookup", {"cred": "", "version": "quick-lookup.fpack/1", "request_id": "q2b", "source": "en-zh", "text": "bank"})
        _, d_wc = http_post(port, "/api/fp/v1/lookup", {"cred": "0" * 64, "version": "quick-lookup.fpack/1", "request_id": "q3", "source": "en-zh", "text": "bank"})
        _, d_wv = http_post(port, "/api/fp/v1/lookup", {"cred": cred_r, "version": "quick-lookup.fpack/0", "request_id": "q4", "source": "en-zh", "text": "bank"})
        _, d_forge = http_post(port, "/api/fp/v1/lookup", {"cred": cred_r, "principal": "auto-input", "version": "quick-lookup.fpack/1", "request_id": "q5", "source": "en-zh", "text": "bank"})
        _, d_cap_direct = http_post(port, "/api/fp/v1/lookup", {"cred": cred_cap, "version": "quick-lookup.fpack/1", "request_id": "q6", "source": "en-zh", "text": "bank"})
        pol = None
        cred_r = cred_cap = None
        ok = (good_i.get("status") == "ok" and good_i.get("principal") == "auto-input"
              and good_r.get("status") == "ok" and good_r.get("principal") == "auto-reader"
              and unk_b.get("status") == "unauthorized" and unk_b.get("items") == []
              and caponly_b.get("status") == "unauthorized" and scope_b.get("status") == "unauthorized"
              and ver_b.get("status") == "version_mismatch"
              and d_ok.get("status") == "ok" and d_ok.get("principal") == "auto-reader"
              and code_nc == 400 and not d_nc.get("items")
              and d_empty.get("status") == "unauthorized" and d_empty.get("items") == []
              and d_wc.get("status") == "unauthorized"
              and d_wv.get("status") == "version_mismatch"
              and d_forge.get("status") == "ok" and d_forge.get("principal") == "auto-reader"
              and d_cap_direct.get("status") == "unauthorized")
        return ok, {"broker_good": good_i.get("status"), "unknown_caller": unk_b.get("status"),
                    "cap_only_lookup": caponly_b.get("status"), "scope_deny": scope_b.get("status"),
                    "broker_ver": ver_b.get("status"), "direct_no_cred_code": code_nc, "direct_empty_cred": d_empty.get("status"),
                    "direct_wrong_ver": d_wv.get("status"),
                    "forged_body_principal_resolved_to": d_forge.get("principal"), "direct_cap_only_lookup": d_cap_direct.get("status")}

    # C5: wrong exe peer occupying endpoint -> zero text delivery for lookup and open.
    def c5_fake_peer_zero_delivery():
        panel_close()
        rb(["ensure"])
        kill_service()
        received = []
        lookup_posts = []

        class FakeH(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/api/health":
                    body = b'{"status":"ok","interface":"quick-lookup.fpack/1"}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                received.append(raw)
                if self.path == "/api/fp/v1/lookup":
                    lookup_posts.append(raw)
                    body = b'{"version":"quick-lookup.fpack/1","request_id":"x","status":"ok","principal":"fake","items":[]}'
                else:
                    body = b'{"status":"ok","interface":"quick-lookup.fpack/1"}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), FakeH)
        th = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        th.start()
        canary = "CANARY-087-ZERO-LEAK-7451"
        infile = Path(install_doc["state_dir"]) / "canary-in.txt"
        infile.write_text(canary, encoding="utf-8")
        try:
            rc_l, _, jl = rb(["lookup", "--caller", "auto-reader", "--source", "en-zh"], canary)
            rc_o, _, jo = rb(["open", "--caller", "auto-reader", "--in", str(infile)])
            fake_alive = th.is_alive()
            leaked = any(canary.encode("utf-8") in b for b in received)
            ok = (rc_l == 3 and jl.get("status") == "peer_unverified" and jl.get("items") == []
                  and rc_o == 3 and jo.get("status") == "peer_unverified"
                  and len(lookup_posts) == 0 and not leaked and fake_alive and not infile.exists())
            detail = {"lookup_rc": rc_l, "lookup_status": jl.get("status"), "open_rc": rc_o, "open_status": jo.get("status"),
                      "fake_lookup_posts": len(lookup_posts), "canary_leaked": leaked, "fake_alive": fake_alive,
                      "infile_removed": not infile.exists()}
        finally:
            srv.shutdown()
            srv.server_close()
            time.sleep(0.2)
            rb(["ensure"])
        return ok, detail

    # C6: cold concurrent ensure from two callers -> exactly one service instance and data identity.
    def c6_cold_concurrent():
        panel_close()
        kill_service()
        t0 = time.perf_counter()
        outs = []
        lock = threading.Lock()

        def w():
            rc, ms, j = rb(["ensure"], timeout=8.0)
            with lock:
                outs.append((rc, ms, j))

        ts = [threading.Thread(target=w) for _ in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=8.0)
        wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        pids = {j.get("pid") for rc, _, j in outs if rc == 0 and j.get("ok")}
        spawned_n = sum(1 for _, _, j in outs if j.get("spawned"))
        lp = listener_pid()
        # Concurrent headless lookups on the single service also succeed for both callers.
        _, _, q1 = rb(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank")
        _, _, q2 = rb(["lookup", "--caller", "auto-reader", "--source", "zh-reference"], "学而时习之")
        ok = (len(outs) == 2 and len(pids) == 1 and lp in pids and spawned_n == 1
              and q1.get("status") == "ok" and q2.get("status") == "ok" and listener_pid() == lp)
        return ok, {"pids": sorted(p for p in pids if p), "listener_pid": lp, "spawned_count": spawned_n,
                    "cold_concurrent_wall_ms": wall_ms, "both_lookups_ok": q1.get("status") == "ok" and q2.get("status") == "ok"}

    # C7: kill -> explicit trigger recovery; pure cold ensure budget <=2000ms; repeat re-entry.
    def c7_kill_restart_budget():
        rb(["ensure"])
        p1 = listener_pid()
        kill_service()
        rc_e1, ms_e1, j_e1 = rb(["ensure"], timeout=8.0)
        p2 = listener_pid()
        kill_service()
        t0 = time.perf_counter()
        _, _, j_q = rb(["lookup", "--caller", "auto-reader", "--source", "en-zh"], "bank", timeout=8.0)
        rec_wall = round((time.perf_counter() - t0) * 1000.0, 2)
        p3 = listener_pid()
        # Pure ensure process wall for a third cold start.
        kill_service()
        t0 = time.perf_counter()
        _, _, j_e2 = rb(["ensure"], timeout=8.0)
        pure_ensure_wall = round((time.perf_counter() - t0) * 1000.0, 2)
        p4 = listener_pid()
        ok = (rc_e1 == 0 and j_e1.get("ok") and p2 and p1 and p2 != p1
              and j_q.get("status") == "ok" and p3 and p3 != p2 and j_e2.get("ok") and p4 != p3
              and ms_e1 <= 2000.0 and pure_ensure_wall <= 2000.0 and rec_wall <= 2000.0
              and sha256_file(Path(install_doc["service_exe"])) == install_doc["service_sha256"])
        return ok, {"pids_sequence": [p1, p2, p3, p4], "ensure_ms": [ms_e1, pure_ensure_wall],
                    "recovery_lookup_wall_ms": rec_wall, "budget_ms": 2000}

    case("t06_v05_desktop_manifest_strict_identity", c1_desktop_assembly)
    case("t06_v04_bundle_offline_provenance", c2_bundle_offline_provenance)
    case("t06_v04_query_matrix_and_fault_isolation", c3_matrix_and_fault)
    case("t06_v02_broker_and_direct_auth_matrix", c4_auth_matrix)
    case("t06_v02_fake_peer_zero_text_delivery", c5_fake_peer_zero_delivery)
    case("t06_v05_cold_concurrent_single_instance", c6_cold_concurrent)
    case("t06_v05_kill_restart_cold_budget", c7_kill_restart_budget)

    # Explicit PREPARE_HOT_PANEL outside case timer: warm shared panel and pre-verify 10 words.
    t_hp0 = time.perf_counter()
    rb(["ensure"])
    _, _, _ = rb(["open", "--caller", "auto-reader"], "bank", timeout=12.0)
    st_w = None
    dl = time.monotonic() + 5.0
    while time.monotonic() < dl:
        _, _, ps = rb(["panel-state"])
        if ps.get("lookup_state") == "ok" and ps.get("shown_query") == "bank":
            st_w = ps
            break
        time.sleep(0.08)
    assert st_w, "hot panel warm failed"
    hot_words = ["bank", "water", "book", "time", "light", "music", "river", "apple", "school", "bridge"]
    for w in hot_words:
        _, _, hw = rb(["lookup", "--caller", "auto-reader", "--source", "en-zh"], w)
        assert hw.get("status") == "ok", f"hot word {w} not ok: {hw.get('status')}"
    hot_prep_s = round(time.perf_counter() - t_hp0, 3)
    print(f"PREPARE_HOT_PANEL seconds={hot_prep_s}", flush=True)

    def c8_30hot_percentiles():
        marker = json.loads(Path(install_doc["state_dir"], "panel-host.json").read_text(encoding="utf-8"))
        cport, token = int(marker["port"]), marker["token"]
        serves, draws, ext_ms = [], [], []
        for i in range(30):
            w = hot_words[i % len(hot_words)]
            t0_ms = int(time.time() * 1000)
            t_ext0 = time.perf_counter()
            _, rj = http_post(cport, "/intent", {"token": token, "caller": "auto-reader", "text": w,
                                                "origin_hwnd": "0", "source": "", "t0_ms": t0_ms}, timeout=4.0)
            iseq = int(rj.get("intent_seq") or 0)
            assert iseq > 0 and rj.get("ok"), "intent rejected"
            got_s = got_d = None
            ok_st = False
            dl = time.monotonic() + 3.0
            while time.monotonic() < dl:
                _, st = http_post(cport, "/state", {"token": token}, timeout=2.0)
                if st.get("intent_seq") == iseq and st.get("shown_query") == w and st.get("lookup_state") == "ok":
                    sm = st.get("serve_ms") or {}
                    dm = st.get("draw_ms") or {}
                    if str(iseq) in sm:
                        got_s = float(sm[str(iseq)])
                        ok_st = True
                    if str(iseq) in dm:
                        got_d = float(dm[str(iseq)])
                    if got_s is not None:
                        break
                time.sleep(0.012)
            ext_ms.append(round((time.perf_counter() - t_ext0) * 1000.0, 2))
            assert ok_st and got_s is not None, f"hot iteration {i} did not settle ok with serve_ms: {st.get('lookup_state')}"
            serves.append(got_s)
            if got_d is not None:
                draws.append(got_d)
        sp50, sp95 = pct(serves, 0.50), pct(serves, 0.95)
        dp50 = pct(draws, 0.50) if draws else None
        dp95 = pct(draws, 0.95) if draws else None
        ok = sp95 <= 250.0 and len(serves) == 30
        return ok, {"n": 30, "serve_p50_ms": sp50, "serve_p95_ms": sp95, "serve_max_ms": max(serves),
                    "draw_recorded_count": len(draws), "draw_p50_ms": dp50, "draw_p95_ms": dp95,
                    "ext_http_loop_ms_median": pct(ext_ms, 0.5), "budget_serve_p95_ms": 250,
                    "serve_samples": serves}

    case("t06_v05_30hot_panel_serve_percentiles", c8_30hot_percentiles)

    # CLEANUP: close test panel and stop joint service owned by this install.
    t_cl0 = time.perf_counter()
    panel_close()
    time.sleep(0.3)
    kill_service()
    cleanup_s = round(time.perf_counter() - t_cl0, 3)

    key = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
        cpu_name = winreg.QueryValueEx(k, "ProcessorNameString")[0]
    import psutil as _ps
    hw = {"cpu": cpu_name.strip(), "logical_cpus": _ps.cpu_count(logical=True),
          "physical_cores": _ps.cpu_count(logical=False), "mem_gb": round(_ps.virtual_memory().total / (1024**3), 2),
          "platform": platform.platform()}

    passed = sum(1 for r in results if r["ok"])
    summary = {
        "suite": "verify_quick_lookup_release_non_tsf",
        "passed": passed, "total": len(results), "all_passed": passed == len(results),
        "prep_seconds": prep_s, "hot_prep_seconds": hot_prep_s, "cleanup_seconds": cleanup_s,
        "frozen_budgets": {"cold_service_ensure_ms": 2000, "warm_lookup_serve_p95_ms": 250, "cold_panel_window_open_ms": 10000},
        "hardware": hw,
        "install": {"service_sha256": install_doc["service_sha256"], "data_sha256": install_doc["data_sha256"],
                    "resource_versions": install_doc["resource_versions"], "port": port},
        "cases": results,
    }
    out = Path(args.out_json) if args.out_json else work_root / "t06-non-tsf-summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(r"D:/autostack/plan-artifacts/plan-087/joint-install-meta.json").write_text(json.dumps({
        "install_json": str(inst_json), "broker": str(broker), "port": port,
        "install_doc": install_doc,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"SUMMARY T06_NON_TSF {passed}/{len(results)}", flush=True)
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
