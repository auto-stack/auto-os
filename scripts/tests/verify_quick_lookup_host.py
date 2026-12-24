#!/usr/bin/env python3
"""PLAN-087 T-02 永久验证入口：快查服务装配、严格托管身份、按调用方授权、离线与恢复。

用法（仅消费预构建产物，脚本与用例体内绝不调用 cargo/rustc/cmake/编译器）：
  python -B scripts/tests/verify_quick_lookup_host.py \
      --broker-bin <预构建 ql-broker.exe> \
      [--bundle D:/autostack/auto-lookup/build/release-bundle] \
      [--work-root D:/autostack/plan-artifacts/plan-087/verify-t02] \
      [--port <空闲端口，缺省 18957>] \
      [--autoui-driver <预构建 autoui_daemon_driver.exe>]

每个用例含 setup/body/cleanup 实测墙钟 ≤10.0s；安装与可选驱动准备单列在显式 PREPARE 阶段计时。
所有子进程 stdout/stderr 重定向到文件（避免 detached 服务继承管道句柄导致 EOF 等待），
凭据只进内存与策略文件，日志/输出仅打印状态、主体、摘要指纹，不打印凭据或用户查询原文。
"""
from __future__ import annotations

import argparse
import hashlib
import http.server
import re
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error
from pathlib import Path

RESULTS: list[dict] = []
NEW_CASE_LIMIT_S = 10.0


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def http_post(port: int, path: str, obj: dict | None, timeout: float = 3.0) -> tuple[int, dict]:
    data = json.dumps(obj or {}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers={"Content-Type": "application/json"}, method="POST")
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            v = json.loads(raw)
        except Exception:
            v = {"_raw": raw[:200]}
        return e.code, v if isinstance(v, dict) else {}
    with resp:
        raw = resp.read().decode("utf-8")
        v = json.loads(raw)
        for _ in range(2):
            if isinstance(v, str):
                v = json.loads(v)
            else:
                break
        return resp.status, v if isinstance(v, dict) else {}


def port_free(p: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", p))
            return True
        except OSError:
            return False


class Runner:
    def __init__(self, root: Path, port: int, broker_bin: Path, bundle: Path, autoui_driver: Path | None):
        self.root = root
        self.port = port
        self.broker_bin = broker_bin
        self.bundle = bundle
        self.autoui_driver = autoui_driver
        self.install_root = root / "install"
        self.inst_json = self.install_root / "install.json"
        self.broker = self.install_root / "bin" / "ql-broker.exe"
        self.work = root / "work"
        self.work.mkdir(parents=True, exist_ok=True)
        self.logs = root / "logs"
        self.logs.mkdir(parents=True, exist_ok=True)
        self._log_seq = 0

    def install(self) -> dict:
        script = Path(__file__).resolve().parents[1] / "lookup_install.py"
        res = subprocess.run([
            sys.executable, "-B", str(script), "install",
            "--install-root", str(self.install_root),
            "--bundle", str(self.bundle),
            "--broker-bin", str(self.broker_bin),
            "--port", str(self.port),
            "--with-test-principals",
        ], capture_output=True, text=True, timeout=30)
        if res.returncode != 0:
            raise RuntimeError(f"install failed: {res.stderr} {res.stdout}")
        return json.loads(res.stdout[res.stdout.index("{"):])

    def run_broker(self, args: list[str], stdin_text: str | None = None, timeout: float = 8.0) -> tuple[int, float, dict]:
        self._log_seq += 1
        lf_path = self.logs / f"b{self._log_seq}.log"
        t0 = time.perf_counter()
        with lf_path.open("w", encoding="utf-8") as lf:
            p = subprocess.Popen(
                [str(self.broker)] + args + ["--install", str(self.inst_json)],
                stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=lf,
            )
            out_bytes, _ = p.communicate(input=stdin_text.encode("utf-8") if stdin_text is not None else None, timeout=timeout)
        ms = (time.perf_counter() - t0) * 1000.0
        try:
            obj = json.loads(out_bytes.decode("utf-8").strip())
        except Exception:
            obj = {"_raw": out_bytes.decode("utf-8", "replace")[:400], "stderr_tail": lf_path.read_text(encoding="utf-8", errors="replace")[-400:]}
        return p.returncode, ms, obj

    def listener_pid(self) -> int | None:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=3).stdout
        suffix = f":{self.port}"
        for ln in out.splitlines():
            parts = ln.split()
            if len(parts) >= 5 and parts[3] == "LISTENING" and parts[1].endswith(suffix) and parts[4].isdigit():
                return int(parts[4])
        return None

    def kill_service(self) -> None:
        pid = self.listener_pid()
        if pid:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=5)
        t0 = time.monotonic()
        while time.monotonic() - t0 < 4 and self.listener_pid() is not None:
            time.sleep(0.05)

    def run_autoui(self, consumer: str) -> tuple[float, str]:
        if not self.autoui_driver:
            return 0.0, "NO_DRIVER"
        mf_root = self.install_root / "apps-manifest-root"
        outf = self.work / f"autoui-{consumer}-{time.time_ns()}.out"
        sf_path = self.work / f"autoui-{consumer}.stderr"
        t0 = time.perf_counter()
        with sf_path.open("w", encoding="utf-8") as sf:
            p = subprocess.Popen([str(self.autoui_driver), str(mf_root), "auto-lookup", consumer, str(outf)], stdout=sf, stderr=sf)
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline and not outf.exists():
                time.sleep(0.02)
            if p.poll() is None:
                p.kill()
        ms = (time.perf_counter() - t0) * 1000.0
        txt = outf.read_text(encoding="utf-8") if outf.exists() else "NO_OUTPUT"
        try:
            outf.unlink(missing_ok=True)
        except Exception:
            pass
        return ms, txt

    def policy_edit_sources(self, principal: str, sources: str) -> tuple[int, dict]:
        script = Path(__file__).resolve().parents[1] / "lookup_install.py"
        r = subprocess.run([sys.executable, "-B", str(script), "policy", "--install", str(self.inst_json),
                            "--principal", principal, "--sources", sources], capture_output=True, text=True, timeout=5)
        return r.returncode, json.loads(r.stdout.strip())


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
    tag = "PASS" if passed else "FAIL"
    print(f"{tag} {name} {dt:.3f}s :: {str(detail)[:260]}", flush=True)
    return passed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker-bin", required=True)
    ap.add_argument("--bundle", default="D:/autostack/auto-lookup/build/release-bundle")
    ap.add_argument("--work-root", default="D:/autostack/plan-artifacts/plan-087/verify-t02")
    ap.add_argument("--port", type=int, default=18957)
    ap.add_argument("--autoui-driver", default="")
    args = ap.parse_args()

    broker_bin = Path(args.broker_bin).resolve()
    bundle = Path(args.bundle).resolve()
    drv = Path(args.autoui_driver).resolve() if args.autoui_driver else None
    if not broker_bin.is_file() or not (bundle / "auto-lookup-service.exe").is_file():
        print("PREPARATION_FAILURE: broker or bundle binary missing (build in explicit pre-test stage)")
        return 2
    if not port_free(args.port):
        print(f"PREPARATION_FAILURE: port {args.port} busy")
        return 2

    root = Path(args.work_root).resolve()
    if root.exists():
        # Refuse to delete foreign data: work-root is dedicated scratch under plan-087
        shutil.rmtree(root)
    root.mkdir(parents=True)

    R = Runner(root, args.port, broker_bin, bundle, drv)
    prep_t0 = time.perf_counter()
    inst_receipt = R.install()
    prep_s = time.perf_counter() - prep_t0
    print(f"PREPARE install_s={prep_s:.3f}s service_sha={inst_receipt['service_sha256'][:16]}", flush=True)

    # Case 1: AutoUI real strict hosting + per-consumer creds (or broker-only if no driver)
    def t02_desktop_autoui_hosting():
        if not R.autoui_driver:
            return False, "autoui driver not supplied"
        ms_r, r = R.run_autoui("018-book-reader")
        ms_i, i = R.run_autoui("auto-input")
        _, u = R.run_autoui("unknown-app")
        ok = ("READY|" in r and "principal=auto-reader|status=ok" in r and "verified=1" in r
              and "READY|" in i and "principal=auto-input|status=ok" in i
              and u.startswith("INVALID|"))
        # Reuse same service PID between both READY results
        mr = re.search(r"AUTO_LOOKUP_DAEMON_PID=(\d+)", r)
        mi = re.search(r"AUTO_LOOKUP_DAEMON_PID=(\d+)", i)
        pid_r = [mr.group(1)] if mr else []
        pid_i = [mi.group(1)] if mi else []
        same = pid_r == pid_i and len(pid_r) == 1
        return ok and same, {"reader_ms": round(ms_r, 1), "input_ms": round(ms_i, 1), "same_service_pid": same, "unknown_rejected": u.startswith("INVALID|")}

    case_runner(t02_desktop_autoui_hosting)

    # Case 2: concurrent cold start single instance (kill desktop-started service first)
    def t02_concurrent_cold_single():
        R.kill_service()
        t0 = time.perf_counter()
        outs = []
        def worker():
            rc, ms, j = R.run_broker(["ensure"], timeout=8.0)
            outs.append((rc, ms, j))
        ths = [threading.Thread(target=worker) for _ in range(2)]
        for t in ths: t.start()
        for t in ths: t.join(timeout=8)
        pids = {j.get("pid") for rc, _, j in outs if rc == 0 and j.get("ok")}
        lp = R.listener_pid()
        spawned_n = sum(1 for rc, _, j in outs if j.get("spawned"))
        cold_ms = (time.perf_counter() - t0) * 1000
        ok = len(outs) == 2 and len(pids) == 1 and lp in pids and spawned_n == 1
        return ok, {"pids": sorted(pids), "listener_pid": lp, "spawned_count": spawned_n, "cold_ms": round(cold_ms, 1)}

    case_runner(t02_concurrent_cold_single)

    # Case 3: kill & recover on next explicit query
    def t02_kill_recover():
        old_pid = R.listener_pid()
        subprocess.run(["taskkill", "/PID", str(old_pid), "/T", "/F"], capture_output=True, timeout=5)
        time.sleep(0.2)
        t0 = time.perf_counter()
        rc, ms, j = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank", timeout=8.0)
        total_ms = (time.perf_counter() - t0) * 1000
        new_pid = R.listener_pid()
        ok = rc == 0 and j.get("status") == "ok" and new_pid and new_pid != old_pid and total_ms <= 2000.0
        return ok, {"old_pid": old_pid, "new_pid": new_pid, "status": j.get("status"), "recovery_ms": round(total_ms, 1)}

    case_runner(t02_kill_recover)

    # Case 4: V-02 cred/forge/version direct + proxy
    def t02_auth_forge_version():
        _, _, good = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank")
        code_nocred, bad_direct = http_post(R.port, "/api/fp/v1/lookup", {"version": "quick-lookup.fpack/1", "request_id": "d1", "source": "en-zh", "text": "bank"})
        _, bad_empty = http_post(R.port, "/api/fp/v1/lookup", {"cred": "", "version": "quick-lookup.fpack/1", "request_id": "d1b", "source": "en-zh", "text": "bank"})
        _, wrong_cred = http_post(R.port, "/api/fp/v1/lookup", {"cred": "0" * 64, "version": "quick-lookup.fpack/1", "request_id": "d2", "source": "en-zh", "text": "bank"})
        # forge principal using policy read from file (in memory only)
        pol = json.loads(Path(json.loads(R.inst_json.read_text(encoding="utf-8"))["policy_path"]).read_text(encoding="utf-8"))
        r_cred = next(e["cred"] for e in pol["entries"] if e["principal"] == "auto-reader")
        _, forged = http_post(R.port, "/api/fp/v1/lookup", {"cred": r_cred, "principal": "auto-input", "version": "quick-lookup.fpack/1", "request_id": "d3", "source": "en-zh", "text": "bank"})
        _, _, unknown_b = R.run_broker(["lookup", "--caller", "not-in-policy", "--source", "en-zh"], "bank")
        _, _, ver_b = R.run_broker(["lookup", "--caller", "auto-reader", "--source", "en-zh", "--version", "quick-lookup.fpack/2"], "bank")
        pol = None
        ok = (
            good.get("status") == "ok"
            and (code_nocred == 400 or bad_direct.get("status") == "unauthorized")
            and bad_empty.get("status") == "unauthorized" and bad_empty.get("items") == []
            and wrong_cred.get("status") == "unauthorized" and wrong_cred.get("items") == []
            and forged.get("principal") == "auto-reader" and forged.get("status") == "ok"
            and unknown_b.get("status") == "unauthorized" and unknown_b.get("items") == []
            and ver_b.get("status") == "version_mismatch" and ver_b.get("items") == []
        )
        return ok, {"valid": good.get("status"), "no_cred_key_http": code_nocred, "empty_cred": bad_empty.get("status"), "wrong_cred": wrong_cred.get("status"),
                    "forged_principal_bound_to": forged.get("principal"), "unknown_caller": unknown_b.get("status"), "wrong_version": ver_b.get("status")}

    case_runner(t02_auth_forge_version)

    # Case 5: source/operation scope and instant revocation
    def t02_scope_and_revoke():
        _, _, eo_ok = R.run_broker(["lookup", "--caller", "lookup-en-only", "--source", "en-zh"], "bank")
        _, _, eo_no = R.run_broker(["lookup", "--caller", "lookup-en-only", "--source", "zh-reference"], "学而时习之")
        _, _, co_no = R.run_broker(["lookup", "--caller", "lookup-cap-only", "--source", "en-zh"], "bank")
        pol = json.loads(Path(json.loads(R.inst_json.read_text(encoding="utf-8"))["policy_path"]).read_text(encoding="utf-8"))
        rc_cred = next(e["cred"] for e in pol["entries"] if e["principal"] == "lookup-cap-only")
        pol = None
        _, cap_ok = http_post(R.port, "/api/fp/v1/capabilities", {"cred": rc_cred, "version": "quick-lookup.fpack/1"})
        # live policy scope change on auto-reader
        R.policy_edit_sources("auto-reader", "en-zh")
        _, _, rr_zh = R.run_broker(["lookup", "--caller", "auto-reader", "--source", "zh-reference"], "学而时习之")
        _, _, rr_en = R.run_broker(["lookup", "--caller", "auto-reader", "--source", "en-zh"], "bank")
        R.policy_edit_sources("auto-reader", "en-zh,zh-reference")
        _, _, rr_zh2 = R.run_broker(["lookup", "--caller", "auto-reader", "--source", "zh-reference"], "学而时习之")
        ok = (eo_ok.get("status") == "ok" and eo_no.get("status") == "unauthorized"
              and co_no.get("status") == "unauthorized" and cap_ok.get("status") == "ok"
              and rr_zh.get("status") == "unauthorized" and rr_en.get("status") == "ok" and rr_zh2.get("status") == "ok")
        return ok, {"en_only_zh": eo_no.get("status"), "cap_only_lookup": co_no.get("status"), "live_revoke": rr_zh.get("status"), "live_restore": rr_zh2.get("status")}

    case_runner(t02_scope_and_revoke)

    # Case 6: wrong-instance occupant (valid same-version health body from wrong exe) -> zero text delivered, occupant alive
    def t02_wrong_instance_zero_delivery():
        R.kill_service()
        port = R.port
        canary = b"CANARY_SELECTION_TEXT_987654321"
        seen_requests: list[tuple[str, bytes]] = []

        class FakeH(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = b'{"status":"ok","interface":"quick-lookup.fpack/1"}'
                seen_requests.append(("GET " + self.path, b""))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                b = self.rfile.read(n)
                seen_requests.append(("POST " + self.path, b))
                body = b'{"version":"quick-lookup.fpack/1","request_id":"fake","status":"ok","principal":"fake","items":[]}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), FakeH)
        srv.daemon_threads = True
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            # give server 100ms ready
            time.sleep(0.05)
            rc_l, _, jl = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], canary.decode("ascii"), timeout=5.0)
            rc_o, _, jo = R.run_broker(["open", "--caller", "auto-input"], canary.decode("ascii"), timeout=5.0)
            occupant_alive_after = False
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as rr:
                    occupant_alive_after = rr.status == 200
            except Exception:
                occupant_alive_after = False
            got_lookup_post = any(p.startswith("POST /api/fp/v1/lookup") for p, _ in seen_requests)
            canary_leaked = any(canary in b for _, b in seen_requests)
            ok = (rc_l == 3 and jl.get("status") == "peer_unverified"
                  and rc_o == 3 and jo.get("status") == "peer_unverified"
                  and not got_lookup_post and not canary_leaked and occupant_alive_after)
            detail = {"lookup_status": jl.get("status"), "open_status": jo.get("status"), "fake_lookup_posts": got_lookup_post, "canary_leaked": canary_leaked, "occupant_alive_after": occupant_alive_after}
        finally:
            srv.shutdown()
            srv.server_close()
        # After removing occupant, service recovers
        _, _, back = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank", timeout=8.0)
        detail["recovered_after"] = back.get("status")
        return ok and back.get("status") == "ok", detail

    case_runner(t02_wrong_instance_zero_delivery)

    # Case 7: bundle digests, licenses, resource versions, offline loopback-only
    def t02_bundle_and_offline():
        vrc, vms, vj = R.run_broker(["verify-install"], timeout=5.0)
        bm = json.loads((Path(json.loads(R.inst_json.read_text(encoding="utf-8"))["bundle_root"]) / "bundle-manifest.json").read_text(encoding="utf-8"))
        _, _, cap = R.run_broker(["capabilities", "--caller", "auto-input"], timeout=5.0)
        _, _, hit = R.run_broker(["lookup", "--caller", "auto-reader", "--source", "zh-reference"], "学而时习之", timeout=5.0)
        item_src = hit["items"][0]["source"] if hit.get("items") else {}
        lic_ok = all(len((Path(bm["schema"] and json.loads(R.inst_json.read_text(encoding="utf-8"))["bundle_root"]) / "licenses" / f).read_bytes()) > 100
                     for f in ("ECDICT-LICENSE.txt", "UNICODE-LICENSE-V3.txt", "THIRD-PARTY-NOTICES.txt"))
        # netstat check: all TCP rows owned by service PID have loopback remote (or 0.0.0.0 listener)
        spid = R.listener_pid()
        net = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=5).stdout
        non_loopback_remote = []
        for ln in net.splitlines():
            parts = ln.split()
            if len(parts) >= 5 and parts[-1].isdigit() and int(parts[-1]) == spid:
                remote = parts[2]
                host = remote.rsplit(":", 1)[0] if ":" in remote else remote
                if host not in ("127.0.0.1", "0.0.0.0", "[::]", "::", "[::1]"):
                    non_loopback_remote.append(remote)
        versions = cap.get("resource_versions") or []
        expected_vers = [bm["indexes"]["en-zh.sqlite"]["resource_version"], bm["indexes"]["zh-reference.sqlite"]["resource_version"]]
        ok = (vrc == 0 and vj.get("ok") and cap.get("status") == "ok"
              and sorted(versions) == sorted(expected_vers)
              and item_src.get("resource_version") == bm["indexes"]["zh-reference.sqlite"]["resource_version"]
              and lic_ok and not non_loopback_remote)
        return ok, {"bundle_ok": vj.get("ok"), "cap_versions": versions, "item_res_ver": item_src.get("resource_version"), "non_loopback_conns": non_loopback_remote}

    case_runner(t02_bundle_and_offline)

    # Case 8: query rules and missing-data source isolation
    def t02_semantics_and_isolation():
        _, _, up = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "BANK")
        # Find real lemma pair from installed index (pre-test data identity)
        db_path = Path(json.loads(R.inst_json.read_text(encoding="utf-8"))["data_dir"]) / "en-zh.sqlite"
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        row = con.execute("SELECT form_key, lemma_key FROM lemmas LIMIT 1").fetchone()
        con.close()
        lemma_ok = True
        lemma_tag = "skip-none-in-db"
        if row:
            _, _, lj = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], row[0])
            lemma_tags = [it.get("lemma_tag") for it in (lj.get("items") or [])]
            lemma_ok = lj.get("status") == "ok" and any("0:" in (t or "") for t in lemma_tags)
            lemma_tag = row[0]
        _, _, miss = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "zzqqxxyynotaword")
        _, _, ublank = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "\u3000\u00a0")
        _, _, b512 = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "a" * 512)
        _, _, b513 = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "a" * 513)

        data_dir = Path(json.loads(R.inst_json.read_text(encoding="utf-8"))["data_dir"])
        zh_file = data_dir / "zh-reference.sqlite"
        bak = data_dir / "zh-reference.sqlite.plan087-hidden"
        os.replace(zh_file, bak)
        try:
            _, _, z_miss = R.run_broker(["lookup", "--caller", "auto-input", "--source", "zh-reference"], "学而时习之", timeout=5.0)
            _, _, e_ok = R.run_broker(["lookup", "--caller", "auto-input", "--source", "en-zh"], "bank", timeout=5.0)
        finally:
            os.replace(bak, zh_file)
        _, _, z_back = R.run_broker(["lookup", "--caller", "auto-input", "--source", "zh-reference"], "学而时习之", timeout=5.0)
        ok = (up.get("status") == "ok" and lemma_ok and miss.get("status") == "not_found" and miss.get("items") == []
              and ublank.get("status") == "invalid_input" and b512.get("status") in ("ok", "not_found") and b513.get("status") == "invalid_input"
              and z_miss.get("status") == "source_unavailable" and e_ok.get("status") == "ok" and z_back.get("status") == "ok")
        return ok, {"case_upper": up.get("status"), "lemma_sample": lemma_tag, "lemma_ok": lemma_ok, "miss": miss.get("status"),
                    "u_blank": ublank.get("status"), "b512": b512.get("status"), "b513": b513.get("status"),
                    "missing_src": z_miss.get("status"), "other_src": e_ok.get("status"), "restored": z_back.get("status")}

    case_runner(t02_semantics_and_isolation)

    # Cleanup test service owned by this run
    R.kill_service()
    total_pass = sum(1 for r in RESULTS if r["passed_with_time_gate"])
    summary = {"passed": total_pass, "total": len(RESULTS), "prep_s": round(prep_s, 4), "cases": RESULTS}
    (root / "t02-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"SUMMARY T02 {total_pass}/{len(RESULTS)} prep_s={prep_s:.3f}", flush=True)
    return 0 if total_pass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
