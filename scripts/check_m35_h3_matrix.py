#!/usr/bin/env python3
"""OS-100 V-04: compare H3 entry identities and a B05 run to the sealed H2 pair.

Read only. No store import or execution of received programs. A successful
check can be used for OS-102 preparation, never as evidence of GUI interaction.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path, PurePosixPath
import sys
import time

import m35_release_candidate as h2


def keyed(rows):
    result = {}
    for row in rows:
        key = (row["app_id"], row["entry"], row["mode"])
        h2.require(key not in result, f"duplicate identity {key}")
        result[key] = row
    return result


def check_entries(gen, out, rows):
    expected = keyed(h2.expectations(gen))
    actual = keyed(rows)
    h2.require(expected.keys() == actual.keys(), f"{gen}: entry set differs")
    root = f"{out}/payload"
    for key, spec in expected.items():
        # Rebuild from the OS launch contract, independent of H3 row order.
        spec["argv"] = [a.replace("@ROOT@", root) for a in spec["argv"]]
        spec.update(services=[], phase="non-graphical only")
        if spec["menu"]:
            spec["desktop_file"] = f"{out}/share/applications/{spec['menu']}"
        if spec["rqhost"]:
            spec["rqhost"] = spec["rqhost"].replace("@ROOT@", root)
            spec["rqhost_argv"] = [spec["rqhost"], "rqhost", "--pipe", "<short-unique-name>"]
        h2.require(actual[key] == spec, f"{gen}: identity mismatch {key}")
    return expected


def check_log(path, expected):
    observed = set()
    controls = {
        "A/missing-default": (1, "missing independent release manifest"),
        "B/missing-default": (1, "missing independent release manifest"),
        "synthetic/missing-service": (1, "has no bound provider"),
        "synthetic/bound-service": (0, "verified launcher_pid="),
    }
    for line in path.read_bytes().splitlines():
        row = json.loads(line, object_pairs_hook=h2.unique)
        if set(row) == {"total"}:
            continue
        key = row["key"]
        h2.require(key not in observed, f"duplicate observation {key}")
        observed.add(key)
        if key in controls:
            code, message = controls[key]
            h2.require(row["rc"] == code and message in row["stderr"]
                       and " spawned " not in row["stderr"], f"wrong control result {key}")
            continue
        h2.require(key in expected, f"unexpected observation {key}")
        argv, identity = expected[key]
        log = row["stderr"]
        h2.require(row["argv"] == argv and row["rc"] == 0
                   and log.count("[auto-os-launch] verified ") == 1
                   and identity in log and " spawned " not in log, f"wrong B05 result {key}")
    missing = (expected.keys() | controls.keys()) - observed
    h2.require(not missing, f"missing observations: {sorted(missing)}")


def verify(directory, seal, pair, h2_seal, log):
    receipt = h2.read_json(directory / "h3.json", seal)
    h2.require(receipt["h2_sha256"] == h2_seal, "H2 seal mismatch")
    source = h2.load_index(pair, h2_seal)
    h2.require(receipt["producer"] == source["pins"]["repos"]["auto-os"]["rev"], "producer mismatch")
    h2.require(set(receipt["generations"]) == {"A", "B"}, "expected A/B")
    files = h2.inventory(directory)
    del files["h3.json"]
    h2.require(files.keys() == receipt["receipt_files"].keys(), "receipt set differs")
    for name, path in files.items():
        h2.require(h2.digest(path) == receipt["receipt_files"][name], f"bad receipt: {name}")

    observations = {}
    audits = {}
    for gen, info in receipt["generations"].items():
        audit = h2.read_json(files[f"{gen}.audit.json"])
        audits[gen] = audit
        out = info["out"]
        h2.require(PurePosixPath(out).parent == PurePosixPath("/nix/store")
                   and out.endswith(f"-aunix-m35-desktop-{gen}") and audit["generation"] == gen
                   and all(audit[k] == info[k] for k in ("drv", "out", "nar")), f"{gen}: wrong store")
        original = source["generations"][gen]
        h2.require(audit["apps"] == original["apps"] and audit["tools"] == original["tools"],
                   f"{gen}: app or tool drift")
        payload = {name[8:]: meta["sha256"] for name, meta in audit["files"].items()
                   if name.startswith("payload/")}
        h2.require(payload == original["files"], f"{gen}: payload drift")
        for (app, entry, mode), spec in check_entries(gen, out, audit["entries"]).items():
            target = f"share/autoos/packages/{app}/bin/autonix-{app}"
            digest = payload[target]
            h2.require(digest == original["apps"][app]["elf_sha256"]
                       and not original["apps"][app]["services"], f"{gen}: wrong app {app}")
            identity = f" app_id={app} render_mode={mode} target={out}/payload/{target} elf_sha256={digest} "
            observations[f"{gen}/{app}/{entry}/{mode}"] = spec["argv"], identity
    check_log(files["matrix.log"], observations)
    if log is not None:
        check_log(log, observations)
    return audits


def controls(audits):
    """Exercise the actual semantic gate after decoding, without changing a seal."""
    for gen, audit in audits.items():
        for fault, reason in (("omit", "entry set"), ("duplicate", "duplicate identity"),
                              ("replace-key", "entry set"), ("wrong-generation", "identity mismatch")):
            start = time.monotonic()
            rows = deepcopy(audit["entries"])
            if fault == "omit":
                rows.pop()
            elif fault == "duplicate":
                rows[-1] = rows[0]
            elif fault == "replace-key":
                rows[-1]["app_id"] = "service-counter"
            else:
                other = audits["B" if gen == "A" else "A"]
                rows[-1]["argv"][-1] = rows[-1]["argv"][-1].replace(audit["out"], other["out"])
            try:
                check_entries(gen, audit["out"], rows)
            except ValueError as exc:
                if reason not in str(exc):
                    raise
            else:
                raise ValueError(f"{gen}: accepted {fault}")
            print(f"{gen} rejected {fault} {time.monotonic() - start:.6f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--h3", type=Path, required=True)
    parser.add_argument("--h3-sha256", required=True)
    parser.add_argument("--h2", type=Path, required=True)
    parser.add_argument("--h2-sha256", required=True)
    parser.add_argument("--replay-log", type=Path)
    parser.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    try:
        reports = verify(args.h3, args.h3_sha256, args.h2, args.h2_sha256, args.replay_log)
        if args.controls:
            controls(reports)
        print("verified 16 B05 entries", "and replay" if args.replay_log else "(receipt only)")
    except (KeyError, IndexError, ValueError, TypeError, OSError) as error:
        sys.exit(f"OS-100 H3 rejected: {error}")
