"""Read and verify the SHA-256 identities in an AutoOS desktop candidate stamp."""

import hashlib
import json
import re
from pathlib import Path

ARTIFACTS = ("auto-ui-tool.exe", "ui-desktop.exe", "auto.exe")


def verify_candidate(directory: Path) -> dict[str, str]:
    manifest = json.loads((directory / "ace-candidate.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("format") != 1:
        raise ValueError("unsupported candidate manifest format")
    sha256 = manifest.get("sha256")
    if not isinstance(sha256, dict):
        raise ValueError("candidate manifest has no SHA-256 map")

    verified = {}
    for name in ARTIFACTS:
        expected = sha256.get(name)
        if not isinstance(expected, str) or re.fullmatch(r"[0-9a-fA-F]{64}", expected) is None:
            raise ValueError(f"{name}: missing or invalid SHA-256")
        with (directory / name).open("rb") as artifact:
            actual = hashlib.file_digest(artifact, "sha256").hexdigest()
        if actual != expected.lower():
            raise ValueError(f"{name}: SHA-256 mismatch (expected {expected}, got {actual})")
        verified[name] = actual
    return verified
