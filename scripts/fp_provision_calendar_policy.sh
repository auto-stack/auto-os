#!/usr/bin/env bash
set -euo pipefail
POLICY_PATH="${1:-${XDG_DATA_HOME:-$HOME/.local/share}/auto-calendar/data/fp-policy.json}"
python3 - "$POLICY_PATH" <<'PY'
import json, os, secrets, sys
path = os.path.abspath(sys.argv[1])
os.makedirs(os.path.dirname(path), exist_ok=True)
existing = []
if os.path.exists(path):
    with open(path, "r", encoding="utf-8") as f:
        existing = json.load(f).get("entries", [])
todo_cred = next((e["cred"] for e in existing if e.get("principal") == "auto-todo"), None)
if not todo_cred:
    todo_cred = secrets.token_hex(32)
notes_cred = next((e["cred"] for e in existing if e.get("principal") == "auto-notes"), None)
if not notes_cred:
    notes_cred = secrets.token_hex(32)
entries = [e for e in existing if e.get("principal") not in ("auto-todo", "auto-notes")]
entries.append({
    "cred": todo_cred,
    "principal": "auto-todo",
    "app_id": "013-todo",
    "operations": ["query_range", "quick_create", "get", "receipt"],
    "scopes": ["calendar:read", "calendar:write", "calendar:agenda"],
})
entries.append({
    "cred": notes_cred,
    "principal": "auto-notes",
    "app_id": "015-notes",
    "operations": ["query_range", "quick_create", "get", "receipt"],
    "scopes": ["calendar:read", "calendar:agenda"],
})
tmp = path + ".tmp"
with open(tmp, "w", encoding="utf-8", newline="\n") as f:
    json.dump({"entries": entries}, f, ensure_ascii=False, indent=2)
os.replace(tmp, path)
print("Calendar FeaturePack policy is ready:", path)
PY
