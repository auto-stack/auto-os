#!/usr/bin/env python3
"""Check the M3.5 S5b Spark acceptance ledger against the frozen app inventory.

The ledger is the only place PLAN-105 records Spark results. One row is one
entry x backend x window x adopted product commit x scenario on one host. Each
grid (entry, backend, window) must carry the scenario the inventory registered
for that entry. The checker refuses missing rows, double counting, a batch
declared delivered without an executed row or with an open row, a "已验" row
that lacks evidence or still has an unverified stage, and a delivered batch
whose product clone moved past the adopted commit in source. It never proves a
result itself: evidence is a reference to material kept outside the repository.
"""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

FORMAT = "auto-os/m35-spark-ledger/1"
TARGET = "spark_native"
HOST = {"host": "Spark", "isa": "aarch64", "protocol": "X11", "target": TARGET}
STATUSES = ("已验", "失败", "阻塞", "未验", "不适用")
STAGES = ("build", "launch", "interact", "failure", "restore", "install", "exit")
CLOSED = ("已验", "不适用")
GRID = tuple((b, w) for b in ("av", "a2r") for w in ("independent", "rq"))
SHA = re.compile(r"[a-f0-9]{40}")
ROW_FIELDS = ("entry", "product", "batch", "backend", "window", "host", "adopted", "scenario",
              "status", "stages", "evidence", "reason", "recheck", "pin", "basis")
DELTA_FIELDS = ("entry", "adopted", "head", "kind", "owner", "condition")


def require(value, reason):
    if not value:
        raise ValueError(reason)


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def binding(inventory):
    """Machine-independent part of an inventory: registration, pins and scenarios."""
    rows = {name: {"batch": e["batch"], "product": e["product_id"], "launch": e["launch"], "check": e["check"],
                   "pin": e["source"].get("pin")}
            for name, e in sorted(inventory["entries"].items())}
    return hashlib.sha256(encode({"os_revision": inventory["inputs"]["os_revision"], "entries": rows})).hexdigest()


def key(row):
    return tuple(row[name] for name in ("entry", "backend", "window", "host", "adopted", "scenario"))


def grids(entry):
    if entry["launch"] == "native":
        return (("native", "none"),)
    return GRID


def load(path):
    raw = Path(path).read_bytes()
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def check(ledger, inventory):
    require(ledger.get("format") == FORMAT, "unknown ledger format")
    for name, value in HOST.items():
        require(ledger.get(name) == value, f"ledger is not a {TARGET} record: {name}")
    require(ledger.get("os_revision") == inventory["inputs"]["os_revision"],
            "ledger OS revision differs from inventory")
    require(ledger.get("inventory_binding") == binding(inventory), "ledger inventory binding mismatch")
    entries = inventory["entries"]
    rows = ledger.get("rows")
    require(isinstance(rows, list) and rows, "ledger has no rows")
    seen, by_grid = set(), {}
    for row in rows:
        require(set(row) == set(ROW_FIELDS), f"unexpected row fields: {sorted(row)}")
        entry = entries.get(row["entry"])
        require(entry is not None, f"unknown entry {row['entry']}")
        require(key(row) not in seen, f"duplicate row {key(row)}")
        seen.add(key(row))
        require(row["product"] == entry["product_id"] and row["batch"] == entry["batch"],
                f"row product/batch differs from inventory: {row['entry']}")
        require(row["host"] == HOST["host"], f"bad host {row['host']}: {key(row)}")
        require(row["status"] in STATUSES, f"bad status {row['status']}")
        require(set(row["stages"]) == set(STAGES) and all(v in STATUSES for v in row["stages"].values()),
                f"bad stages: {key(row)}")
        pin = entry["source"].get("pin") or entry["source"].get("sibling", {}).get("version") \
            or entry["source"].get("local", {}).get("version")
        require(row["pin"] == pin, f"row pin differs from inventory: {row['entry']}")
        require(row["adopted"] == "none" or SHA.fullmatch(str(row["adopted"])),
                f"adopted commit must be a full Git revision: {row['entry']}")
        if row["status"] == "不适用":
            require(row.get("basis"), f"不适用 without basis: {key(row)}")
        elif row["status"] == "已验":
            require(row.get("evidence") and row.get("recheck"), f"已验 without evidence/recheck: {key(row)}")
            open_stages = [s for s in STAGES if row["stages"][s] not in CLOSED]
            require(not open_stages, f"已验 with open stages {open_stages}: {key(row)}")
            for stage in STAGES:
                require(row["stages"][stage] != "不适用" or row.get("basis"),
                        f"stage 不适用 without basis: {key(row)}")
        else:
            require(row.get("reason") and row.get("recheck"), f"open row without reason/recheck: {key(row)}")
        by_grid.setdefault((row["entry"], row["backend"], row["window"]), []).append(row)
    for name, entry in sorted(entries.items()):
        for backend, window in grids(entry):
            owned = by_grid.get((name, backend, window))
            require(owned, f"missing grid {backend}/{window} for {name}")
            require(any(r["scenario"] == entry["check"] for r in owned),
                    f"grid {backend}/{window} for {name} lacks the registered scenario")
    heads = ledger.get("clone_heads", {})
    require(set(heads) <= set(entries), "clone_heads names an unknown entry")
    deltas = ledger.get("deltas", [])
    changed = {name for name, head in heads.items()
               if head != "none" and {r["adopted"] for r in rows if r["entry"] == name} - {"none"} - {head}}
    recorded = set()
    for delta in deltas:
        require(set(delta) == set(DELTA_FIELDS), "unexpected delta fields")
        name = delta["entry"]
        require(name in changed, f"delta for an unchanged or unknown entry: {name}")
        require(name not in recorded, f"duplicate delta {name}")
        recorded.add(name)
        require(delta["kind"] in ("docs", "tests", "source") and delta["head"] == heads[name]
                and SHA.fullmatch(str(delta["adopted"])), f"bad delta {name}")
        if delta["kind"] == "source":
            require(delta["owner"] and delta["condition"], f"source delta without owner/condition: {name}")
    require(changed == recorded, f"unrecorded clone deltas: {sorted(changed - recorded)}")
    source_moved = {d["entry"] for d in deltas if d["kind"] == "source"}
    counts = {
        "entries": len({r["entry"] for r in rows}), "products": len({e["product_id"] for e in entries.values()}),
        "rows": len(rows), "grids": len(by_grid),
        "launch": sorted(e["id"] for e in entries.values() if e["batch"] == "首发"),
        "later": sum(e["batch"] != "首发" for e in entries.values()),
        "jade": sorted(inventory["products"]["AutoJade"]),
        "source_deltas": sorted(source_moved),
        "status": dict(Counter(r["status"] for r in rows)),
    }
    require(counts["entries"] == len(entries) and counts["grids"] ==
            sum(len(grids(e)) for e in entries.values()), "entry or grid count mismatch")
    declared = ledger.get("batches", {})
    require(set(declared) == {e["batch"] for e in entries.values()}, "batch declarations incomplete")
    for batch, state in sorted(declared.items()):
        owned = [r for r in rows if r["batch"] == batch]
        passed = [r for r in owned if r["status"] == "已验"]
        require(state in ("open", "partial", "delivered"), f"bad batch state {batch}: {state}")
        require(state == "open" or passed, f"batch {batch} declared {state} without an executed row")
        if state == "delivered":
            open_rows = [key(r) for r in owned if r["status"] not in CLOSED]
            require(not open_rows, f"batch {batch} declared delivered with open rows: {open_rows[:3]}")
            moved = sorted(source_moved & {r["entry"] for r in owned})
            require(not moved, f"batch {batch} declared delivered with source deltas: {moved}")
    return counts


def render(ledger):
    out = ["| 入口 | 批次 | 后端/窗口 | 采用提交 | 场景 | 状态 | 未闭阶段 | 依据或原因 |",
           "|---|---|---|---|---|---|---|---|"]
    order = lambda r: (r["batch"] != "首发", r["batch"], r["entry"], r["backend"], r["window"], r["scenario"])
    for row in sorted(ledger["rows"], key=order):
        open_stages = "/".join(s for s in STAGES if row["stages"][s] not in CLOSED) or "—"
        note = row.get("evidence") or row.get("reason") or row.get("basis") or ""
        out.append(f"| `{row['entry']}` | {row['batch']} | {row['backend']}/{row['window']} | "
                   f"`{str(row['adopted'])[:10]}` | {row['scenario']} | {row['status']} | {open_stages} | {note} |")
    return "\n".join(out) + "\n"


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("check", "render"))
    ap.add_argument("--ledger", required=True, type=Path)
    ap.add_argument("--inventory", required=True, type=Path,
                    help="inventory.json written by m35_linux_inventory.py on any machine")
    args = ap.parse_args()
    try:
        ledger, _ = load(args.ledger)
        inventory, digest = load(args.inventory)
        counts = check(ledger, inventory)
        if args.command == "render":
            sys.stdout.write(render(ledger))
        else:
            print(json.dumps(counts, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"ledger rejected: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
