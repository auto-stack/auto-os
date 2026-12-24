#!/usr/bin/env python3
"""AutoLookup quick-lookup install, policy provisioning and bundle verification (PLAN-087 T-02).

Usage (Python 3 stdlib only):
  python -B scripts/lookup_install.py install --install-root <dir> \
      [--bundle D:/autostack/auto-lookup/build/release-bundle] \
      [--broker-bin <ql-broker.exe>] [--lookupfp-dir <auto-lookup/src/front/components>] \
      [--port 17857] [--mcp-port 0] [--with-test-principals] [--register-hkcu]
  python -B scripts/lookup_install.py verify --install <install.json>
  python -B scripts/lookup_install.py policy --install <install.json> \
      --principal <p> --sources en-zh,zh-reference
  python -B scripts/lookup_install.py hkcu-remove --install-root <dir>

Never writes query text or policy credentials to stdout. Install receipt prints
paths, ports, principals and SHA-256 digests only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
import winreg
from pathlib import Path

SCHEMA = "quick-lookup-install/v1"
INTERFACE = "quick-lookup.fpack/1"
HKCU_KEY = r"Software\AutoOS\QuickLookup"
DEFAULT_BUNDLE = Path(r"D:/autostack/auto-lookup/build/release-bundle")
DEFAULT_LOOKUPFP = Path(r"D:/autostack/auto-lookup/src/front/components")
DEFAULT_AUTO_EXE = Path(r"D:/autostack/auto-man/target/debug/auto.exe")
WORKTREE_ROOT = Path(__file__).resolve().parents[1]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json_nobom(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp.write_bytes(raw)
    os.replace(tmp, path)


def fwd(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/")


def verify_bundle_dir(bundle: Path) -> dict:
    bm_path = bundle / "bundle-manifest.json"
    bm = json.loads(bm_path.read_text(encoding="utf-8"))
    if bm.get("interface_version") != INTERFACE:
        raise SystemExit(f"bundle interface mismatch: {bm.get('interface_version')}")
    files = bm.get("files") or {}
    for rel, meta in files.items():
        p = bundle.joinpath(*rel.split("/"))
        if not p.is_file():
            raise SystemExit(f"bundle missing required file: {rel}")
        actual = sha256_file(p)
        if actual.lower() != str(meta["sha256"]).lower():
            raise SystemExit(f"bundle sha256 mismatch: {rel}")
    for lic in ("ECDICT-LICENSE.txt", "UNICODE-LICENSE-V3.txt", "THIRD-PARTY-NOTICES.txt"):
        if not (bundle / "licenses" / lic).is_file():
            raise SystemExit(f"bundle missing license file: {lic}")
    return bm


def copy_bundle(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for rel in ["auto-lookup-service.exe", "bundle-manifest.json"]:
        shutil.copy2(src / rel, dst / rel)
    for sub in ("data", "licenses"):
        target = dst / sub
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(src / sub, target)


def build_policy_entries(with_test_principals: bool) -> list[dict]:
    entries = [
        {
            "cred": secrets.token_hex(32),
            "principal": "auto-input",
            "operations": ["capabilities", "lookup"],
            "sources": ["en-zh", "zh-reference"],
        },
        {
            "cred": secrets.token_hex(32),
            "principal": "auto-reader",
            "operations": ["capabilities", "lookup"],
            "sources": ["en-zh", "zh-reference"],
        },
    ]
    if with_test_principals:
        entries.append(
            {
                "cred": secrets.token_hex(32),
                "principal": "lookup-en-only",
                "operations": ["capabilities", "lookup"],
                "sources": ["en-zh"],
            }
        )
        entries.append(
            {
                "cred": secrets.token_hex(32),
                "principal": "lookup-cap-only",
                "operations": ["capabilities"],
                "sources": ["en-zh", "zh-reference"],
            }
        )
    return entries


def set_hkcu_values(install_json: Path, broker_exe: Path) -> None:
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, HKCU_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "InstallJson", 0, winreg.REG_SZ, str(install_json.resolve()))
        winreg.SetValueEx(k, "BrokerPath", 0, winreg.REG_SZ, str(broker_exe.resolve()))


def clear_hkcu_values(expected_install_json: str | None = None) -> dict:
    removed = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, HKCU_KEY, 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as k:
            for name in ("InstallJson", "BrokerPath"):
                try:
                    val, _ = winreg.QueryValueEx(k, name)
                except FileNotFoundError:
                    continue
                if name == "InstallJson" and expected_install_json and val != expected_install_json:
                    continue
                removed[name] = val
                winreg.DeleteValue(k, name)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, HKCU_KEY)
        except OSError:
            pass
    except FileNotFoundError:
        pass
    return removed


def write_manifest_root(install_root: Path, manifest_entry: dict, install_root_data: dict, worktree_manifest: Path) -> Path:
    manifest_dir = install_root / "apps-manifest-root"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    repo_dir = Path(install_root_data["service_exe"]).parent
    rel_repo = os.path.relpath(repo_dir, manifest_dir).replace("\\", "/")
    entry = dict(manifest_entry)
    entry["id"] = "auto-lookup"
    entry["repo"] = rel_repo
    entry["kind"] = "repo"
    entry["status"] = "active"
    ports = sorted({17856, int(install_root_data["port"])})
    entry["ports"] = ports
    dm = dict(manifest_entry["daemon"])
    dm["port"] = int(install_root_data["port"])
    dm["bin"] = "auto-lookup-service.exe"
    dm["data_root"] = fwd(Path(install_root_data["data_dir"]))
    dm["env"] = {
        "AUTO_LOOKUP_DATA": fwd(Path(install_root_data["data_dir"])),
        "AUTO_LOOKUP_FP_POLICY": fwd(Path(install_root_data["policy_path"])),
    }
    if "host" in dm and "consumer_credentials" in dm["host"]:
        pol_fwd = fwd(Path(install_root_data["policy_path"]))
        for cid in dm["host"]["consumer_credentials"]:
            cc = dict(dm["host"]["consumer_credentials"][cid])
            cc["path"] = pol_fwd
            dm["host"]["consumer_credentials"][cid] = cc
    entry["daemon"] = dm
    mf = worktree_manifest
    doc = json.loads(mf.read_text(encoding="utf-8")) if mf.is_file() else {"apps": []}
    apps = [a for a in doc.get("apps", []) if a.get("id") != "auto-lookup"]
    apps.append(entry)
    doc["apps"] = apps
    out = manifest_dir / "apps.manifest"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_inst = sub.add_parser("install")
    p_inst.add_argument("--install-root", required=True)
    p_inst.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    p_inst.add_argument("--broker-bin", default="")
    p_inst.add_argument("--lookupfp-dir", default=str(DEFAULT_LOOKUPFP))
    p_inst.add_argument("--port", type=int, default=17857)
    p_inst.add_argument("--mcp-port", type=int, default=0)
    p_inst.add_argument("--window-title", default="AutoLookup 快查")
    p_inst.add_argument("--auto-exe", default=str(DEFAULT_AUTO_EXE))
    p_inst.add_argument("--with-test-principals", action="store_true")
    p_inst.add_argument("--register-hkcu", action="store_true")

    p_ver = sub.add_parser("verify")
    p_ver.add_argument("--install", required=True)

    p_pol = sub.add_parser("policy")
    p_pol.add_argument("--install", required=True)
    p_pol.add_argument("--principal", required=True)
    p_pol.add_argument("--sources", required=True)

    p_hk = sub.add_parser("hkcu-remove")
    p_hk.add_argument("--install-root", default="")

    args = ap.parse_args()
    if args.cmd == "hkcu-remove":
        removed = clear_hkcu_values()
        print(json.dumps({"ok": True, "removed_keys": sorted(removed.keys())}))
        return 0

    if args.cmd == "verify":
        inst = json.loads(Path(args.install).read_text(encoding="utf-8"))
        bundle = Path(inst["bundle_root"])
        bm = verify_bundle_dir(bundle)
        data_dir = Path(inst["data_dir"])
        checks = {
            "service_exe": sha256_file(Path(inst["service_exe"])) == inst["service_sha256"].lower(),
            "en-zh": sha256_file(data_dir / "en-zh.sqlite") == bm["files"]["data/en-zh.sqlite"]["sha256"],
            "zh-reference": sha256_file(data_dir / "zh-reference.sqlite") == bm["files"]["data/zh-reference.sqlite"]["sha256"],
            "policy": Path(inst["policy_path"]).is_file(),
            "licenses": all((bundle / "licenses" / f).is_file() for f in ("ECDICT-LICENSE.txt", "UNICODE-LICENSE-V3.txt", "THIRD-PARTY-NOTICES.txt")),
        }
        ok = all(checks.values())
        print(json.dumps({"ok": ok, "checks": checks, "interface": INTERFACE}, ensure_ascii=False))
        return 0 if ok else 1

    if args.cmd == "policy":
        inst_path = Path(args.install)
        inst = json.loads(inst_path.read_text(encoding="utf-8"))
        pol_path = Path(inst["policy_path"])
        raw = pol_path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            raise SystemExit("policy has BOM")
        pol = json.loads(raw.decode("utf-8"))
        srcs = [s.strip() for s in args.sources.split(",") if s.strip()]
        found = False
        for e in pol.get("entries", []):
            if e.get("principal") == args.principal:
                e["sources"] = srcs
                found = True
        if not found:
            print(json.dumps({"ok": False, "error": "principal_not_found"}))
            return 1
        write_json_nobom(pol_path, pol)
        print(json.dumps({"ok": True, "principal": args.principal, "sources": srcs}))
        return 0

    # install
    src_bundle = Path(args.bundle).resolve()
    bm = verify_bundle_dir(src_bundle)
    root = Path(args.install_root).resolve()
    bundle_dst = root / "bundle"
    copy_bundle(src_bundle, bundle_dst)
    verify_bundle_dir(bundle_dst)

    broker_src = Path(args.broker_bin).resolve() if args.broker_bin else root / "bin" / "ql-broker.exe"
    broker_dst = root / "bin" / "ql-broker.exe"
    broker_dst.parent.mkdir(parents=True, exist_ok=True)
    if broker_src != broker_dst:
        shutil.copy2(broker_src, broker_dst)
    broker_sha = sha256_file(broker_dst)

    data_dir = bundle_dst / "data"
    policy_path = root / "policy" / "fp-policy.json"
    policy = {"entries": build_policy_entries(args.with_test_principals)}
    write_json_nobom(policy_path, policy)
    # Verify no BOM and valid round-trip.
    assert not policy_path.read_bytes().startswith(b"\xef\xbb\xbf")

    lookupfp = Path(args.lookupfp_dir).resolve()
    panel_at = lookupfp / "fp_lookup_panel.at"
    if not panel_at.is_file():
        raise SystemExit(f"lookupfp dir missing fp_lookup_panel.at: {lookupfp}")
    panel_sha = sha256_file(panel_at)

    install_doc = {
        "schema": SCHEMA,
        "interface_version": INTERFACE,
        "port": args.port,
        "service_exe": fwd(bundle_dst / "auto-lookup-service.exe"),
        "service_sha256": bm["files"]["auto-lookup-service.exe"]["sha256"],
        "data_dir": fwd(data_dir),
        "policy_path": fwd(policy_path),
        "state_dir": fwd(root / "state"),
        "bundle_root": fwd(bundle_dst),
        "data_sha256": {
            "en-zh": bm["files"]["data/en-zh.sqlite"]["sha256"],
            "zh-reference": bm["files"]["data/zh-reference.sqlite"]["sha256"],
        },
        "resource_versions": {
            "en-zh": bm["indexes"]["en-zh.sqlite"]["resource_version"],
            "zh-reference": bm["indexes"]["zh-reference.sqlite"]["resource_version"],
        },
        "resource_ids": {
            "en-zh": bm["indexes"]["en-zh.sqlite"]["resource_id"],
            "zh-reference": bm["indexes"]["zh-reference.sqlite"]["resource_id"],
        },
        "lookupfp_dir": fwd(lookupfp),
        "lookupfp_panel_sha256": panel_sha,
        "window_title": args.window_title,
        "auto_exe": fwd(Path(args.auto_exe)),
        "panel_mcp_port": args.mcp_port,
        "panel_dir": fwd(root / "panel"),
        "broker_sha256": broker_sha,
    }
    install_json = root / "install.json"
    write_json_nobom(install_json, install_doc)

    manifest_entry = {
        "id": "auto-lookup",
        "repo": "../auto-lookup",
        "kind": "repo",
        "launch": "ace",
        "ports": [17856, args.port],
        "status": "active",
        "added": "2026-12-24",
        "daemon": {
            "port": args.port,
            "bin": "build/release-bundle/auto-lookup-service.exe",
            "env_port": "AUTO_HTTP_PORT",
            "health_interface": INTERFACE,
            "strict_identity": True,
            "ready_timeout_ms": 10000,
            "instance_key": "quick-lookup:default",
            "data_root": "%APPDATA%/auto-lookup/data",
            "env": {
                "AUTO_LOOKUP_DATA": "%APPDATA%/auto-lookup/data",
                "AUTO_LOOKUP_FP_POLICY": "%APPDATA%/auto-lookup/data/fp-policy.json",
            },
            "host": {
                "consumer_credentials": {
                    "auto-input": {
                        "env": "AUTO_LOOKUP_FP_CRED",
                        "path": "%APPDATA%/auto-lookup/data/fp-policy.json",
                        "principal": "auto-input",
                        "field": "cred",
                    },
                    "018-book-reader": {
                        "env": "AUTO_LOOKUP_FP_CRED",
                        "path": "%APPDATA%/auto-lookup/data/fp-policy.json",
                        "principal": "auto-reader",
                        "field": "cred",
                    },
                }
            },
        },
    }
    manifest_root_path = write_manifest_root(root, manifest_entry, install_doc, WORKTREE_ROOT / "apps.manifest")

    hkcu_set = False
    if args.register_hkcu:
        set_hkcu_values(install_json, broker_dst)
        hkcu_set = True

    receipt = {
        "ok": True,
        "install_json": str(install_json.resolve()),
        "broker_exe": str(broker_dst.resolve()),
        "broker_sha256": broker_sha,
        "service_exe": install_doc["service_exe"],
        "service_sha256": install_doc["service_sha256"],
        "port": args.port,
        "manifest_root": str(manifest_root_path.parent.resolve()),
        "principals": [e["principal"] for e in policy["entries"]],
        "resource_versions": install_doc["resource_versions"],
        "hkcu_registered": hkcu_set,
    }
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
