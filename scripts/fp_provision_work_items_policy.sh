#!/usr/bin/env bash
set -euo pipefail
POLICY_PATH="${1:-${XDG_DATA_HOME:-$HOME/.local/share}/auto-todo/data/fp-policy.json}"
SCOPE="${2:-note:n-1}"
python3 - "$POLICY_PATH" "$SCOPE" <<'PY'
import json, os, secrets, sys
path, scope = os.path.abspath(sys.argv[1]), sys.argv[2]
os.makedirs(os.path.dirname(path), exist_ok=True)
existing = []
if os.path.exists(path):
    with open(path, "r", encoding="utf-8") as f:
        existing = json.load(f).get("entries", [])
cred = next((e["cred"] for e in existing if e.get("principal") == "auto-notes"), None)
if not cred:
    cred = secrets.token_hex(32)
cal_cred = next((e["cred"] for e in existing if e.get("principal") == "auto-calendar"), None)
if not cal_cred:
    cal_cred = secrets.token_hex(32)
entries = [e for e in existing if e.get("principal") not in ("auto-notes", "auto-calendar")]
entries.append({
    "cred": cred,
    "principal": "auto-notes",
    "app_id": "015-notes",
    "operations": ["query", "create", "link", "set_done", "get", "receipt", "unlink"],
    "scopes": [scope],
})
entries.append({
    "cred": cal_cred,
    "principal": "auto-calendar",
    "app_id": "016-calendar",
    "operations": ["query_schedule", "schedule_create", "reschedule", "set_done", "get", "receipt", "unlink"],
    "scopes": ["calendar:schedule"],
})
tmp = path + ".tmp"
with open(tmp, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"entries": entries}, f, ensure_ascii=False, indent=2)
os.replace(tmp, path)
print("Work Items policy is ready.")
PY
