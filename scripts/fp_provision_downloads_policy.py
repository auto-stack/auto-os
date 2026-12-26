#!/usr/bin/env python3
"""POSIX/cross-platform AutoGet downloads.fpack/1 policy provisioner & upgrader.

Parity with `scripts/fp_provision_downloads_policy.ps1` (which handles native
Windows FileShare locking):
- Provisions/upgrades three managed principals (`auto-get-center`,
  `auto-explorer`, `auto-scape`) in `fp-policy.json`.
- Preserves existing valid 64-hex credentials across re-runs and legacy-to-
  unified upgrades (zero credential churn), and preserves valid non-managed
  entries while rejecting malformed entries or credential collisions/shadowing.
- Uses an exclusive POSIX `fcntl.flock` lock file and atomic temp-write +
  `0o600` + `os.replace`, failing closed if post-write audit is not valid.
- Provides `--check` audit mode to classify an existing policy as
  `unified_direct_submit`, `unified_with_legacy_compat`, `legacy_handoff_only`,
  `missing`, or `invalid`.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows should use fp_provision_downloads_policy.ps1
    fcntl = None

CRED_RE = re.compile(r"^[0-9a-f]{64}$")
OWNER_OPS = ["submit", "get", "list", "pause", "resume", "cancel", "retry"]
CENTER_GLOBAL_OPS = [
    "get",
    "list",
    "sources",
    "pause",
    "resume",
    "cancel",
    "retry",
    "receipt",
]
LEGACY_HANDOFF_OPS = [
    "handoff_prepare",
    "handoff_confirm",
    "handoff_get",
    "handoff_abandon",
]
MANAGED_PRINCIPALS = ("auto-get-center", "auto-explorer", "auto-scape")


def default_paths() -> tuple[Path, Path, Path, Path]:
    home = Path.home()
    if os.name == "nt" and os.environ.get("APPDATA"):
        policy = Path(os.environ["APPDATA"]) / "auto-get" / "data" / "fp-policy.json"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        base = Path(xdg) if xdg else (home / ".config")
        policy = base / "auto-get" / "data" / "fp-policy.json"
    downloads = home / "Downloads"
    return policy, downloads, downloads / "AutoGet", downloads / "AutoScape"


def _as_str_list(val: object) -> list[str] | None:
    if not isinstance(val, list):
        return None
    if not all(isinstance(x, str) and x for x in val):
        return None
    return val


def classify_policy(policy_path: Path) -> dict:
    if not policy_path.is_file():
        return {"status": "missing", "policy_path": str(policy_path), "principals": []}
    try:
        raw = json.loads(policy_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {
            "status": "invalid",
            "reason": f"json_parse_error: {exc}",
            "policy_path": str(policy_path),
            "principals": [],
        }
    entries = raw.get("entries") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        return {
            "status": "invalid",
            "reason": "missing_entries_array",
            "policy_path": str(policy_path),
            "principals": [],
        }

    by_principal: dict[str, dict] = {}
    creds_seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            return {
                "status": "invalid",
                "reason": "non_object_entry",
                "policy_path": str(policy_path),
                "principals": [],
            }
        principal = entry.get("principal")
        cred = entry.get("cred")
        if not isinstance(principal, str) or not principal:
            return {
                "status": "invalid",
                "reason": "missing_principal",
                "policy_path": str(policy_path),
                "principals": [],
            }
        if principal in by_principal:
            return {
                "status": "invalid",
                "reason": f"duplicate_principal:{principal}",
                "policy_path": str(policy_path),
                "principals": [],
            }
        if not isinstance(cred, str) or not CRED_RE.match(cred):
            return {
                "status": "invalid",
                "reason": f"invalid_cred:{principal}",
                "policy_path": str(policy_path),
                "principals": [],
            }
        if cred in creds_seen:
            return {
                "status": "invalid",
                "reason": "duplicate_credential",
                "policy_path": str(policy_path),
                "principals": [],
            }
        ops = _as_str_list(entry.get("operations"))
        if ops is None:
            return {
                "status": "invalid",
                "reason": f"invalid_operations:{principal}",
                "policy_path": str(policy_path),
                "principals": [],
            }
        if "global_operations" in entry and _as_str_list(entry.get("global_operations")) is None:
            return {
                "status": "invalid",
                "reason": f"invalid_global_operations:{principal}",
                "policy_path": str(policy_path),
                "principals": [],
            }
        scopes = _as_str_list(entry.get("dir_scopes"))
        if scopes is None:
            return {
                "status": "invalid",
                "reason": f"invalid_dir_scopes:{principal}",
                "policy_path": str(policy_path),
                "principals": [],
            }
        creds_seen.add(cred)
        by_principal[principal] = entry

    missing = [p for p in MANAGED_PRINCIPALS if p not in by_principal]
    if missing:
        return {
            "status": "invalid",
            "reason": f"missing_managed_principals:{','.join(missing)}",
            "policy_path": str(policy_path),
            "principals": sorted(by_principal.keys()),
        }

    # Verify auto-get-center & auto-explorer required operations and non-empty dir_scopes
    center = by_principal["auto-get-center"]
    explorer = by_principal["auto-explorer"]
    scape = by_principal["auto-scape"]

    center_ops = set(center["operations"])
    center_global = set(center.get("global_operations") or [])
    explorer_ops = set(explorer["operations"])
    scape_ops = set(scape["operations"])

    if not set(OWNER_OPS + ["sources", "receipt"]).issubset(center_ops) or not set(
        CENTER_GLOBAL_OPS
    ).issubset(center_global) or not center["dir_scopes"]:
        return {
            "status": "invalid",
            "reason": "incomplete_center_permissions_or_scopes",
            "policy_path": str(policy_path),
            "principals": sorted(by_principal.keys()),
        }

    if not set(OWNER_OPS).issubset(explorer_ops) or not explorer["dir_scopes"]:
        return {
            "status": "invalid",
            "reason": "incomplete_explorer_permissions_or_scopes",
            "policy_path": str(policy_path),
            "principals": sorted(by_principal.keys()),
        }

    if not scape["dir_scopes"]:
        return {
            "status": "invalid",
            "reason": "missing_scape_dir_scopes",
            "policy_path": str(policy_path),
            "principals": sorted(by_principal.keys()),
        }

    required_unified = set(OWNER_OPS + ["receipt"])
    has_legacy = bool(scape_ops.intersection(LEGACY_HANDOFF_OPS))
    if required_unified.issubset(scape_ops):
        mode = "unified_with_legacy_compat" if has_legacy else "unified_direct_submit"
    elif has_legacy and "submit" not in scape_ops:
        mode = "legacy_handoff_only"
    else:
        return {
            "status": "invalid",
            "reason": "incomplete_scape_permissions",
            "policy_path": str(policy_path),
            "auto_scape_operations": sorted(scape_ops),
            "principals": sorted(by_principal.keys()),
        }

    return {
        "status": mode,
        "policy_path": str(policy_path),
        "auto_scape_operations": sorted(scape_ops),
        "principals": sorted(by_principal.keys()),
    }


def _validate_and_partition_existing(
    existing: list,
) -> tuple[dict[str, str], list[dict], set[str]]:
    """Validates every entry in existing `entries` (fail closed on malformed or
    colliding entries) and separates managed principals from preserved custom entries."""
    managed_creds: dict[str, str] = {}
    preserved_other: list[dict] = []
    seen_principals: set[str] = set()
    seen_creds: set[str] = set()

    for idx, entry in enumerate(existing):
        if not isinstance(entry, dict):
            raise ValueError(f"Invalid non-object policy entry at index {idx}.")
        principal = entry.get("principal")
        cred = entry.get("cred")
        if not isinstance(principal, str) or not principal:
            raise ValueError(f"Missing or invalid principal at index {idx}.")
        if principal in seen_principals:
            raise ValueError(f"Duplicate policy entry for principal '{principal}'.")
        if not isinstance(cred, str) or not CRED_RE.match(cred):
            raise ValueError(f"Invalid stored credential for principal '{principal}'.")
        if cred in seen_creds:
            raise ValueError(
                f"Credential collision detected for principal '{principal}'."
            )
        seen_principals.add(principal)
        seen_creds.add(cred)

        if principal in MANAGED_PRINCIPALS:
            managed_creds[principal] = cred
        else:
            if _as_str_list(entry.get("operations")) is None:
                raise ValueError(
                    f"Invalid operations list for non-managed principal '{principal}'."
                )
            if "global_operations" in entry and _as_str_list(entry.get("global_operations")) is None:
                raise ValueError(
                    f"Invalid global_operations list for non-managed principal '{principal}'."
                )
            if _as_str_list(entry.get("dir_scopes")) is None:
                raise ValueError(
                    f"Invalid dir_scopes list for non-managed principal '{principal}'."
                )
            preserved_other.append(entry)

    return managed_creds, preserved_other, seen_creds


def _mint_unique_cred(used_creds: set[str]) -> str:
    while True:
        cand = secrets.token_hex(32)
        if cand not in used_creds:
            used_creds.add(cand)
            return cand


def provision_policy(
    policy_path: Path,
    explorer_root: Path,
    center_root: Path,
    scape_root: Path,
    keep_legacy_handoff: bool = False,
) -> dict:
    policy_path = policy_path.resolve()
    explorer_root = explorer_root.resolve()
    center_root = center_root.resolve()
    scape_root = scape_root.resolve()

    for d in (policy_path.parent, explorer_root, center_root, scape_root):
        d.mkdir(parents=True, exist_ok=True)

    lock_path = Path(f"{policy_path}.lock")
    lock_file = open(lock_path, "a+", encoding="utf-8")
    try:
        if fcntl is not None:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)

        existing: list = []
        prior_status = "missing"
        if policy_path.is_file():
            prior_status = classify_policy(policy_path)["status"]
            raw = json.loads(policy_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
                raise ValueError("Invalid downloads policy entries.")
            existing = raw["entries"]

        managed_creds, preserved_other, used_creds = _validate_and_partition_existing(existing)

        center_cred = managed_creds.get("auto-get-center") or _mint_unique_cred(used_creds)
        explorer_cred = managed_creds.get("auto-explorer") or _mint_unique_cred(used_creds)
        scape_cred = managed_creds.get("auto-scape") or _mint_unique_cred(used_creds)

        scape_ops = list(OWNER_OPS) + ["receipt"]
        if keep_legacy_handoff:
            scape_ops.extend(LEGACY_HANDOFF_OPS)

        entries = preserved_other + [
            {
                "cred": center_cred,
                "principal": "auto-get-center",
                "source_app_id": "auto-get",
                "operations": list(OWNER_OPS) + ["sources", "receipt"],
                "global_operations": list(CENTER_GLOBAL_OPS),
                "dir_scopes": [str(center_root)],
            },
            {
                "cred": explorer_cred,
                "principal": "auto-explorer",
                "source_app_id": "explorer",
                "operations": list(OWNER_OPS),
                "dir_scopes": [str(explorer_root)],
            },
            {
                "cred": scape_cred,
                "principal": "auto-scape",
                "source_app_id": "autoscape",
                "operations": scape_ops,
                "dir_scopes": [str(scape_root)],
            },
        ]

        all_creds = [e["cred"] for e in entries]
        if len(set(all_creds)) != len(entries):
            raise ValueError("Download credentials must be globally distinct across all entries.")

        payload = json.dumps({"entries": entries}, indent=2, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(
            prefix=".downloads-policy-", dir=str(policy_path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp_name, 0o600)
            os.replace(tmp_name, policy_path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

        after = classify_policy(policy_path)
        if after["status"] not in ("unified_direct_submit", "unified_with_legacy_compat"):
            raise ValueError(
                f"Post-write policy validation failed: {after.get('status')} ({after.get('reason')})"
            )

        return {
            "ok": True,
            "prior_status": prior_status,
            "current_status": after["status"],
            "policy_path": str(policy_path),
            "principals": after["principals"],
        }
    finally:
        if fcntl is not None:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
        lock_file.close()


def main() -> int:
    def_policy, def_exp, def_ctr, def_scape = default_paths()
    parser = argparse.ArgumentParser(
        description="Provision or upgrade AutoGet downloads.fpack/1 fp-policy.json"
    )
    parser.add_argument("--policy-path", type=Path, default=def_policy)
    parser.add_argument("--explorer-root", type=Path, default=def_exp)
    parser.add_argument("--center-root", type=Path, default=def_ctr)
    parser.add_argument("--scape-root", type=Path, default=def_scape)
    parser.add_argument(
        "--keep-legacy-handoff",
        action="store_true",
        help="Retain legacy handoff_* operations on auto-scape during transitional migration",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Audit existing fp-policy.json without modifying it",
    )
    args = parser.parse_args()

    if args.check:
        res = classify_policy(args.policy_path)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["status"] in ("unified_direct_submit", "unified_with_legacy_compat") else 2

    try:
        res = provision_policy(
            policy_path=args.policy_path,
            explorer_root=args.explorer_root,
            center_root=args.center_root,
            scape_root=args.scape_root,
            keep_legacy_handoff=args.keep_legacy_handoff,
        )
    except Exception as exc:
        print(
            json.dumps({"ok": False, "error": str(exc)}, indent=2, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
