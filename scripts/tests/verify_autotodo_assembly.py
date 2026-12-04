#!/usr/bin/env python3
"""verify_autotodo_assembly.py — AutoOS PLAN-092 V-01..V-04 候选装配与退役验收。

用法（auto-os 仓根或 worktree 根）：
    python scripts/tests/verify_autotodo_assembly.py
"""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

OS_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = OS_ROOT / "apps.manifest"
GITMODULES = OS_ROOT / ".gitmodules"
WORK_ITEMS_EXE = Path("D:/autostack/auto-todo/target/release/work-items-service.exe")
NOTES_RELEASE_CANDIDATE = Path("D:/autostack/auto-lang/target/generated-consumers/f3f98a9e/release/auto-notes-30db9907-back.exe")
NOTES_ROOT = Path("D:/autostack/auto-notes")
KANBAN_ROOT = Path("D:/autostack/auto-kanban")
AUTO_CLI = Path("D:/autostack/auto-man/target/debug/auto.exe")

results = []
timings = []
_case_start = [None]


def begin_case():
    _case_start[0] = time.time()


def record(step, ok, detail="", prepared=False):
    elapsed = None
    if _case_start[0] is not None:
        elapsed = time.time() - _case_start[0]
        timings.append({"step": step, "seconds": round(elapsed, 3), "prepared": prepared})
        _case_start[0] = None
    results.append({"step": step, "ok": bool(ok), "detail": detail,
                    "seconds": elapsed, "prepared": prepared})
    print(("PASS" if ok else "FAIL") + ": " + step + ((" — " + detail) if detail else ""), flush=True)
    return ok


def alloc_ports(n):
    socks, ports = [], []
    while len(ports) < n:
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        if p not in ports:
            socks.append(s)
            ports.append(p)
        else:
            s.close()
    for s in socks:
        s.close()
    return ports


def _decode_json(raw):
    if not raw or not raw.strip():
        return {}
    try:
        val = json.loads(raw)
    except Exception:
        return {"ok": False, "err_code": "raw_text", "err_detail": raw[:200]}
    depth = 0
    while isinstance(val, str) and depth < 3:
        try:
            val = json.loads(val)
        except Exception:
            break
        depth += 1
    return val if isinstance(val, dict) else {"ok": False, "err_code": "non_dict", "err_detail": str(val)[:200]}


def http(method, url, body=None, timeout=10):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, _decode_json(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return e.code, _decode_json(e.read().decode("utf-8", "replace"))
    except Exception as e:
        return 0, {"ok": False, "err_code": "conn_failed", "err_detail": str(e)[:120]}


def spawn_exe(exe_path, cwd, port, extra_env, log_path, health="/api/health", timeout_s=30):
    env = dict(os.environ)
    env.update(extra_env)
    env["AUTO_HTTP_PORT"] = str(port)
    lg = open(log_path, "w", encoding="utf-8")
    p = subprocess.Popen([str(exe_path)], cwd=str(cwd), env=env,
                         stdin=subprocess.DEVNULL, stdout=lg, stderr=subprocess.STDOUT)
    deadline = time.time() + timeout_s
    ready = False
    while time.time() < deadline:
        if p.poll() is not None:
            break
        code, body = http("GET", f"http://127.0.0.1:{port}{health}", timeout=2)
        if code == 200:
            if isinstance(body, str):
                try:
                    body = json.loads(body)
                except Exception:
                    pass
            if isinstance(body, dict):
                ready = True
                break
        time.sleep(0.25)
    return p, lg, ready


def kill_tree(proc, lg):
    if proc is not None and proc.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if lg is not None:
        lg.close()


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    wd = Path(tempfile.mkdtemp(prefix="os092-verify-"))
    print(f"workdir: {wd}", flush=True)

    # ── V-01: Manifest daemon, policy provisioner, single listener, dual-host ──
    begin_case()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    apps_by_id = {a["id"]: a for a in manifest.get("apps", [])}
    todo_app = apps_by_id.get("013-todo", {})
    daemon = todo_app.get("daemon", {})
    notes_cred_cfg = daemon.get("host", {}).get("consumer_credentials", {}).get("015-notes", {})
    cal_cred_cfg = daemon.get("host", {}).get("consumer_credentials", {}).get("016-calendar", {})
    record("v01-manifest-daemon-contract",
           daemon.get("port") == 17815
           and daemon.get("health_interface") == "work-items.fpack/1"
           and daemon.get("strict_identity") is True
           and notes_cred_cfg.get("env") == "WORK_ITEMS_FP_CRED"
           and notes_cred_cfg.get("principal") == "auto-notes"
           and cal_cred_cfg.get("env") == "WORK_ITEMS_FP_CRED"
           and cal_cred_cfg.get("principal") == "auto-calendar"
           and WORK_ITEMS_EXE.is_file(),
           f"port={daemon.get('port')} exe={WORK_ITEMS_EXE.is_file()}")

    todo_data = wd / "todo-data"
    notes_data = wd / "notes-data"
    todo_data.mkdir(parents=True, exist_ok=True)
    notes_data.mkdir(parents=True, exist_ok=True)
    pol_path = todo_data / "fp-policy.json"

    begin_case()
    prov_ps1 = OS_ROOT / "scripts" / "fp_provision_work_items_policy.ps1"
    r1 = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(prov_ps1), "-PolicyPath", str(pol_path)],
                        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    raw1 = pol_path.read_bytes()
    e1 = {e["principal"]: e for e in json.loads(raw1.decode("utf-8")).get("entries", [])}
    cred1 = e1.get("auto-notes", {}).get("cred", "")
    cal_cred1 = e1.get("auto-calendar", {}).get("cred", "")
    r2 = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(prov_ps1), "-PolicyPath", str(pol_path)],
                        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    e2 = {e["principal"]: e for e in json.loads(pol_path.read_text(encoding="utf-8")).get("entries", [])}
    cred2 = e2.get("auto-notes", {}).get("cred", "")
    cal_cred2 = e2.get("auto-calendar", {}).get("cred", "")
    record("v01-policy-provisioner-idempotent",
           r1.returncode == 0 and r2.returncode == 0
           and not raw1.startswith(b"\xef\xbb\xbf")
           and len(cred1) == 64 and cred1 == cred2
           and len(cal_cred1) == 64 and cal_cred1 == cal_cred2
           and "unlink" in e2.get("auto-notes", {}).get("operations", [])
           and "calendar:schedule" in e2.get("auto-calendar", {}).get("scopes", [])
           and "query_schedule" in e2.get("auto-calendar", {}).get("operations", []),
           f"notes_len={len(cred1)} cal_len={len(cal_cred1)}")

    # Port conflict negative control
    begin_case()
    p_conflict, p_todo, p_notes = alloc_ports(3)
    dummy = socket.socket()
    dummy.bind(("127.0.0.1", p_conflict))
    dummy.listen(1)
    c_proc, c_log, c_ready = spawn_exe(
        WORK_ITEMS_EXE, Path("D:/autostack/auto-todo"), p_conflict,
        {"AUTO_TODO_DATA": str(todo_data), "TODO_FP_POLICY": str(pol_path)},
        wd / "conflict.log", timeout_s=4
    )
    dummy_alive = True
    try:
        dummy.getsockname()
    except Exception:
        dummy_alive = False
    kill_tree(c_proc, c_log)
    dummy.close()
    record("v01-port-conflict-refused-blocker-safe", (not c_ready) and dummy_alive)

    # Start work-items-service + auto-notes release service
    B_TODO = f"http://127.0.0.1:{p_todo}"
    B_NOTES = f"http://127.0.0.1:{p_notes}"
    t_proc, t_log, t_ready = spawn_exe(
        WORK_ITEMS_EXE, Path("D:/autostack/auto-todo"), p_todo,
        {"AUTO_TODO_DATA": str(todo_data), "TODO_FP_POLICY": str(pol_path)},
        wd / "todo-svc.log", timeout_s=20
    )
    n_proc = n_log = None
    try:
        record("v01-work-items-service-ready", t_ready, f"port={p_todo}", prepared=True)
        begin_case()
        c_h, b_h = http("GET", B_TODO + "/api/health")
        record("v01-health-interface",
               c_h == 200 and b_h.get("interface") == "work-items.fpack/1"
               and b_h.get("data_root", "").replace("\\", "/") == str(todo_data).replace("\\", "/"),
               str(b_h.get("interface")))

        n_proc, n_log, n_ready = spawn_exe(
            NOTES_RELEASE_CANDIDATE, NOTES_ROOT, p_notes,
            {
                "NOTES_DATA_DIR": str(notes_data),
                "AUTO_ALLOW_PARTIAL_DB": "1",
                "NOTES_TEST_MODE": "1",
                "013_TODO_DAEMON": B_TODO,
                "WORK_ITEMS_FP_CRED": cred1,
            },
            wd / "notes-svc.log", timeout_s=20
        )
        record("v01-notes-service-ready", n_ready, f"port={p_notes}", prepared=True)

        begin_case()
        _, n_cr = http("POST", B_NOTES + "/api/notes", {"title": "OS092评审", "body": "B", "folder": "", "request_id": "os92-n1"})
        nid = n_cr.get("id", 1) if isinstance(n_cr, dict) else 1
        _, np_c = http("POST", B_NOTES + "/api/fp/todo/create", {
            "note_id": nid, "title": "OS092-双宿主同源项", "operation_id": "os92-op1", "attempt_id": "att1"
        })
        item_id = np_c.get("item", {}).get("id", 0)
        _, t_items = http("GET", B_TODO + "/api/items")
        _, bad_cred = http("POST", B_TODO + "/api/fp/v1/create", {
            "cred": "0" * 64, "interface_version": "work-items.fpack/1",
            "attempt_id": "x", "operation_id": "op-badc", "scope": "note:n-1", "title": "bad",
            "ref_title": "", "ref_locator": ""
        })
        _, bad_scope = http("POST", B_TODO + "/api/fp/v1/query", {
            "cred": cred1, "interface_version": "work-items.fpack/1", "scope": "note:n-99"
        })
        _, t_items_after = http("GET", B_TODO + "/api/items")
        record("v01-dual-host-same-id-and-rejects",
               np_c.get("ok") is True and item_id > 0
               and any(it["id"] == item_id and it["title"] == "OS092-双宿主同源项" for it in t_items.get("items", []))
               and bad_cred.get("err_code") == "permission_denied"
               and bad_scope.get("err_code") == "permission_denied"
               and len(t_items_after.get("items", [])) == len(t_items.get("items", [])),
               f"item_id=#{item_id}")

        # PLAN-094 V-01: 016-calendar schedule-create -> query-schedule -> reschedule -> set-done -> unlink
        begin_case()
        _, cal_sc = http("POST", B_TODO + "/api/fp/v1/schedule-create", {
            "cred": cal_cred1, "interface_version": "work-items.fpack/1",
            "attempt_id": "os94-a1", "operation_id": "os94-cal-sc-1",
            "scope": "calendar:schedule", "title": "OS094-日历托管日程项",
            "due_date": "2026-11-10", "recurrence": "daily",
            "ref_title": "2026-11-10", "ref_locator": "calendar:2026-11-10"
        })
        cal_item_id = cal_sc.get("item", {}).get("id", 0)
        _, cal_qs = http("POST", B_TODO + "/api/fp/v1/query-schedule", {
            "cred": cal_cred1, "interface_version": "work-items.fpack/1",
            "scope": "calendar:schedule", "from_date": "2026-11-01", "to_date": "2026-11-15"
        })
        _, cal_rs = http("POST", B_TODO + "/api/fp/v1/reschedule", {
            "cred": cal_cred1, "interface_version": "work-items.fpack/1",
            "attempt_id": "os94-a2", "operation_id": "os94-cal-rs-1",
            "scope": "calendar:schedule", "item_id": cal_item_id,
            "due_date": "2026-11-11", "expected_rev": 1
        })
        _, cal_dn = http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": cal_cred1, "interface_version": "work-items.fpack/1",
            "attempt_id": "os94-a3", "operation_id": "os94-cal-dn-1",
            "scope": "calendar:schedule", "item_id": cal_item_id,
            "done": True, "expected_rev": 2
        })
        _, note_ul = http("POST", B_TODO + "/api/fp/v1/unlink", {
            "cred": cred1, "interface_version": "work-items.fpack/1",
            "attempt_id": "os94-a4", "operation_id": "os94-note-ul-1",
            "scope": "note:n-1", "item_id": item_id
        })
        _, note_dn_after = http("POST", B_TODO + "/api/fp/v1/set-done", {
            "cred": cred1, "interface_version": "work-items.fpack/1",
            "attempt_id": "os94-a5", "operation_id": "os94-note-dn-after",
            "scope": "note:n-1", "item_id": item_id, "done": True, "expected_rev": 1
        })
        record("v01-calendar-schedule-and-notes-unlink",
               cal_sc.get("ok") is True and cal_item_id > 0
               and any(x["id"] == cal_item_id for x in cal_qs.get("items", []))
               and cal_rs.get("ok") is True and cal_rs.get("item", {}).get("due_date") == "2026-11-11"
               and cal_dn.get("ok") is True and cal_dn.get("item", {}).get("status") == "done"
               and note_ul.get("ok") is True and note_dn_after.get("err_code") == "permission_denied",
               f"cal_item_id=#{cal_item_id}")
    finally:
        kill_tree(n_proc, n_log)
        kill_tree(t_proc, t_log)

    # ── V-02: Manual + Git board migration & rollback drill ───────────────────
    mig_data = wd / "mig-data"
    mig_data.mkdir(parents=True, exist_ok=True)
    kan_src_dir = wd / "kanban-copy"
    kan_src_dir.mkdir(parents=True, exist_ok=True)
    manual_copy = kan_src_dir / "manual.json"
    boards_copy = kan_src_dir / "boards.json"
    real_manual = KANBAN_ROOT / "data" / "manual.json"
    real_boards = KANBAN_ROOT / "boards.json"
    if real_manual.is_file() and real_boards.is_file():
        shutil.copy2(real_manual, manual_copy)
        shutil.copy2(real_boards, boards_copy)
    else:
        manual_copy.write_text(json.dumps({
            "cards": [
                {"id": "m1", "title": "旧看板任务A", "detail": "d1", "column": "todo", "priority": "P0", "order": 0, "updated_at": ""},
                {"id": "m2", "title": "旧看板任务B", "detail": "d2", "column": "doing", "priority": "P1", "order": 0, "updated_at": ""},
            ]
        }, ensure_ascii=False), encoding="utf-8")
        boards_copy.write_text("[]", encoding="utf-8")
    manual_sha_before = sha256_file(manual_copy)

    # Tiny git plan repo
    git_repo = wd / "git-plans-sample"
    (git_repo / "docs" / "plans").mkdir(parents=True, exist_ok=True)
    (git_repo / "docs" / "plans" / "101-sample.md").write_text(
        "---\nplan_id: PLAN-101\nstatus: executing\ncurrent_step: 1\ntotal_steps: 2\n---\n\n# PLAN-101 示例\n\n- [x] T-01 完成\n- [ ] T-02 待办\n",
        encoding="utf-8"
    )
    boards_copy.write_text(json.dumps({"boards": [
        {"id": "manual", "title": "手动看板", "kind": "manual", "root_env": ""},
        {"id": "sample_plans", "title": "Sample Plans", "kind": "lang_plans", "root_env": "OS092_SAMPLE_GIT", "repo_key": "sample_plans"}
    ]}, ensure_ascii=False), encoding="utf-8")

    # Rollback drill with AUTO_TODO_FAULT=commit_fail
    p_mig = alloc_ports(1)[0]
    B_MIG = f"http://127.0.0.1:{p_mig}"
    m_proc, m_log, m_ready = spawn_exe(
        WORK_ITEMS_EXE, Path("D:/autostack/auto-todo"), p_mig,
        {
            "AUTO_TODO_DATA": str(mig_data),
            "AUTO_TODO_FAULT": "commit_fail",
            "AUTO_KANBAN_DATA": str(manual_copy),
            "AUTO_KANBAN_BOARDS": str(boards_copy),
            "OS092_SAMPLE_GIT": str(git_repo),
        },
        wd / "mig-fault.log", timeout_s=20
    )
    try:
        begin_case()
        _, r_fail = http("POST", B_MIG + "/api/kanban/import-manual", {
            "board_id": "manual", "board_title": "手动看板", "boards_path": str(boards_copy), "manual_path": str(manual_copy)
        })
        _, r_after_fail = http("GET", B_MIG + "/api/items")
        record("v02-commit-fault-rollback-preserves-source",
               m_ready and r_fail.get("ok") is False and r_fail.get("err_code") == "fault_injected"
               and len(r_after_fail.get("items", [])) == 0
               and sha256_file(manual_copy) == manual_sha_before,
               r_fail.get("err_code", ""))
    finally:
        kill_tree(m_proc, m_log)

    # Clean migration + idempotent replay + Git 5-states & original doc revisit
    p_mig2 = alloc_ports(1)[0]
    B_MIG2 = f"http://127.0.0.1:{p_mig2}"
    m2_proc, m2_log, m2_ready = spawn_exe(
        WORK_ITEMS_EXE, Path("D:/autostack/auto-todo"), p_mig2,
        {
            "AUTO_TODO_DATA": str(mig_data),
            "AUTO_KANBAN_DATA": str(manual_copy),
            "AUTO_KANBAN_BOARDS": str(boards_copy),
            "OS092_SAMPLE_GIT": str(git_repo),
        },
        wd / "mig-ok.log", timeout_s=20
    )
    try:
        begin_case()
        expected_cards = json.loads(manual_copy.read_text(encoding="utf-8")).get("cards", [])
        _, r_imp = http("POST", B_MIG2 + "/api/kanban/import-manual", {
            "board_id": "manual", "board_title": "手动看板", "boards_path": str(boards_copy), "manual_path": str(manual_copy)
        })
        _, r_rep = http("POST", B_MIG2 + "/api/kanban/import-manual", {
            "board_id": "manual", "board_title": "手动看板", "boards_path": str(boards_copy), "manual_path": str(manual_copy)
        })
        _, r_git = http("GET", B_MIG2 + "/api/git-boards/sample_plans")
        _, r_src = http("POST", B_MIG2 + "/api/git-boards/source", {
            "board_id": "sample_plans", "rel_path": "docs/plans/101-sample.md"
        })
        _, r_git_items = http("GET", B_MIG2 + "/api/items")
        manual_items = [x for x in r_git_items.get("items", []) if x.get("board_id") == "manual"]
        record("v02-manual-replay-and-git-revisit",
               m2_ready and r_imp.get("ok") is True and r_rep.get("ok") is True and r_rep.get("replayed") is True
               and len(manual_items) == len(expected_cards)
               and r_git.get("state") == "ok" and len(r_git.get("cards", [])) == 1
               and r_src.get("ok") is True and "PLAN-101 示例" in r_src.get("content", ""),
               f"manual_cards={len(manual_items)}")
    finally:
        kill_tree(m2_proc, m2_log)

    # ── V-03 & V-04: Entry migration unit/integration + standalone retirement ─
    begin_case()
    cargo_res = subprocess.run(
        ["cargo", "test", "--offline", "-q", "--manifest-path", str(OS_ROOT / "Cargo.toml"),
         "--target-dir", "D:/autostack/auto-os/target", "-p", "os-desktop", "entry_migration"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60
    )
    record("v03-entry-migration-and-v04-registry-tests",
           cargo_res.returncode == 0 and "4 passed; 0 failed" in cargo_res.stdout,
           "4 passed" if cargo_res.returncode == 0 else (cargo_res.stdout + cargo_res.stderr)[-200:])

    begin_case()
    gm_text = GITMODULES.read_text(encoding="utf-8")
    todo_pin = subprocess.run(["git", "-C", str(OS_ROOT), "ls-tree", "HEAD", "apps/auto-todo"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout
    notes_pin = subprocess.run(["git", "-C", str(OS_ROOT), "ls-tree", "HEAD", "apps/auto-notes"],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout
    kanban_head = subprocess.run(["git", "-C", str(KANBAN_ROOT), "rev-parse", "HEAD"],
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout.strip()
    record("v04-kanban-retired-and-historical-repo-intact",
           "kanban" not in apps_by_id
           and '[submodule "apps/kanban"]' not in gm_text
           and not (OS_ROOT / "apps" / "auto-kanban").exists()
           and "013-todo" in apps_by_id
           and (KANBAN_ROOT / "pac.at").is_file()
           and kanban_head == "1efe9aa8ed2596626bc4ca4c0c66ac948366231c",
           f"todo_pin={bool(todo_pin.strip())} notes_pin={bool(notes_pin.strip())}")

    failed = [r for r in results if not r["ok"]]
    measured = [t for t in timings if t["seconds"] is not None and not t["prepared"]]
    slow = [t for t in measured if t["seconds"] > 10.0]
    if measured:
        print("\n---- per-case timing (measured cases, seconds) ----", flush=True)
        for t in measured:
            print("  %-46s %6.3f" % (t["step"], t["seconds"]), flush=True)
        print("  measured=%d max=%.3f over-10s=%d"
              % (len(measured), max(t["seconds"] for t in measured), len(slow)), flush=True)
    print(f"\n==== verify_autotodo_assembly summary: {len(results)-len(failed)} passed, {len(failed)} failed ====")
    for r in failed:
        print("  FAILED: " + r["step"] + (" — " + r["detail"] if r["detail"] else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
