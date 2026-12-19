#!/usr/bin/env python3
"""OS-104. Use already built binaries only. Every run owns its service and data."""
import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
CLI = SCRIPTS / "reader_notes_dev.py"
BOOK = "18f2bc22-21b2-4509-989b-a40aca12748f"
OTHER = "18f2bc22-21b2-4509-989b-a40aca12748e"
BASE = {"capture", "read", "list_by_book", "update", "receipt"}
VERSION = "notes.fpack/1"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invoke(folder, *args, refusal=None):
    result = subprocess.run([sys.executable, "-B", CLI, "--out", folder, *args],
                            capture_output=True, text=True, timeout=5)
    if refusal:
        assert result.returncode != 0 and refusal in result.stderr, result.stderr
    else:
        assert result.returncode == 0, result.stderr
    return result.stdout + result.stderr


def stage_test(root, args):
    service = Path(args.service)
    inputs = ["--notes-root", args.notes_root, "--commit", args.commit,
              "--generated", args.generated, "--generator", args.generator,
              "--generator-sha256", args.generator_sha256]
    dest = root / "notes"
    invoke(dest, "stage", *inputs, "--service", service, "--sha256", "0"*64,
           refusal="service digest mismatch")
    assert not dest.exists()
    bad_tool = [*inputs[:-1], "0"*64]
    invoke(dest, "stage", *bad_tool, "--service", service, "--sha256", args.sha256,
           refusal="generator digest mismatch")
    assert not dest.exists()
    # Same expected member name, genuine OS-067 executable and its correct hash.
    old = root / service.name
    old.write_bytes((Path(args.notes_root) / "target/release/notes-service.exe").read_bytes())
    assert sha(old) == "f57d004d4e2653ae0dc5d1778fcb4cd805c6e04e4f34b036af70045bc19687ac"
    invoke(dest, "stage", *inputs, "--service", old, "--sha256", sha(old),
           refusal="service does not match generated assembly")
    assert not dest.exists()
    valid = ["stage", *inputs, "--service", service, "--sha256", args.sha256]
    invoke(dest, *valid)
    receipt = json.loads((dest / "receipt.json").read_bytes())
    assert receipt["sha256"] == sha(dest / "notes-service.exe") == args.sha256.lower()
    assert receipt["commit"] == args.commit and receipt["profile"] == "dev"
    assert receipt["generator_sha256"] == args.generator_sha256.lower()
    assert set(receipt["routes"]) == {"capture", "get", "list", "update", "receipt", "import", "delete"}
    assert b'"cred"' not in (dest / "receipt.json").read_bytes()
    invoke(dest, *valid, refusal="output already exists")
    assert sha(dest / "notes-service.exe") == args.sha256.lower()
    print("V-01 rejected wrong digest, OS-067 service and overwrite. Valid service and receipt verified.")


def read_policy(path, book, operations):
    entry, = json.loads(path.read_text(encoding="utf8"))["entries"]
    assert entry["principal"] == "fp-reader" and len(entry["cred"]) == 64
    assert set(entry["operations"]) == operations and entry["book_scopes"] == ["book:"+book]
    return entry["cred"]


@contextmanager
def server(exe, data, policy, cred):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {k:v for k,v in os.environ.items() if not k.startswith(("NOTES_", "AUTO_HTTP_"))}
    env.update(NOTES_DATA_DIR=str(data), NOTES_FP_POLICY=str(policy),
               NOTES_LEGACY_FILE=str(data/"absent.json"), AUTO_HTTP_PORT=str(port))
    process = subprocess.Popen([exe], cwd=data, env=env, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def call(route=None, **fields):
        connection = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            if route is None:
                connection.request("GET", "/api/health")
            else:
                body = json.dumps(dict(cred=cred, interface_version=VERSION, **fields))
                connection.request("POST", "/api/fp/v1/"+route, body,
                                   {"Content-Type":"application/json"})
            response = connection.getresponse()
            assert response.status == 200, (route, response.status)
            value = json.loads(response.read())
            if isinstance(value, str):
                value = json.loads(value)
            return value
        finally:
            connection.close()
    try:
        deadline = time.perf_counter()+2
        while True:
            assert process.poll() is None, "owned service exited"
            try:
                health = call()
                assert health["status"] == "ok" and health["interface"] == VERSION
                break
            except OSError:
                if time.perf_counter() >= deadline:
                    raise
                time.sleep(.02)
        yield call
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=2)


def mutation(op, **fields):
    return dict(attempt_id="attempt-"+op, operation_id=op, **fields)


def grant_test(root, args):
    exe = Path(args.package).resolve() / "notes-service.exe"
    assert sha(exe) == args.sha256.lower()
    assert json.loads((exe.parent / "receipt.json").read_bytes())["sha256"] == sha(exe)
    old = root / "prior.json"
    env = dict(os.environ, NOTES_FP_POLICY=str(old), NOTES_DATA_DIR=str(root))
    subprocess.run(["pwsh", "-NoProfile", "-File", SCRIPTS/"fp_provision_policy.ps1",
                    "-Command", "add-book", "-BookId", BOOK],
                   env=env, check=True, capture_output=True, timeout=4)
    prev = sha(old)
    old_cred = read_policy(old, BOOK, BASE)
    own = root / "reader"
    invoke(own, "grant", "--book-id", "*", refusal="single lowercase Reader book UUID")
    assert not own.exists()
    message = invoke(own, "grant", "--book-id", BOOK)
    policy = own / "fp-policy.json"
    cred = read_policy(policy, BOOK, BASE | {"import", "delete"})
    assert cred != old_cred and cred not in message
    invoke(own, "grant", "--book-id", OTHER, refusal="output already exists")
    assert read_policy(policy, BOOK, BASE | {"import", "delete"}) == cred
    data = own / "data"
    src = dict(book_id="book:"+BOOK, title="OS-104", author="Reader", quote="PDF selection",
               chapter=1, source_hash="sha256:"+"a"*64,
               locator=dict(kind="pdf_text", v=1, value='{"kind":"pdf_text","version":1}'))

    def create(source, op):
        return mutation(op, source_json=json.dumps(source), text="original")

    def restore(source, op):
        row = dict(note_id="restore-"+op, source_json=json.dumps(source),
                   text="roundtrip", tags_json="[]")
        return mutation(op, entries_json=json.dumps([row]), on_conflict="skip")

    other_src = dict(src, book_id="book:"+OTHER)
    with server(exe, data, policy, cred) as call:
        assert call("capture", **create(other_src,"foreign"))["err_code"] == "permission_denied"
        first = call("capture", **create(src,"initial"))["note"]
        nid = first["note_id"]
        assert first["revision"] == 1 and call("get", note_id=nid)["note"]["source"] == src
        listed, = call("list", book_id=src["book_id"], cursor=0, limit=10)["items"]
        assert listed["note_id"] == nid and listed["source"] == src
        assert listed["revision"] == 1 and listed["body"] == "original"
        assert call("update", **mutation("edit", note_id=nid, text="revised",
                                         expected_revision=1))["note"]["revision"] == 2
        assert call("receipt", operation_id="edit")["status"] == "committed"
        assert call("import", **restore(other_src,"badbook"))["receipts"][0]["status"] == "permission_denied"
        assert call("import", **restore(src,"restore"))["receipts"][0]["status"] == "committed"
        assert call("delete", **mutation("trash", note_id=nid, expected_revision=2))["ok"]
        assert call("restore", **mutation("undo", note_id=nid, expected_revision=3))["err_code"] == "permission_denied"
        assert call("search", query="roundtrip",book_ids_json="", cursor=0, limit=10)["err_code"] == "permission_denied"
        assert call("tags", **mutation("label", note_id="restore-restore", tags_json="[]",
                                       expected_revision=1))["err_code"] == "permission_denied"
    with server(exe, data, old, old_cred) as call:
        assert call("import", **restore(src,"old"))["err_code"] == "permission_denied"
        assert call("delete", **mutation("olddelete", note_id="restore-restore",
                                         expected_revision=1))["err_code"] == "permission_denied"
    with server(exe, data, policy, cred) as call:
        items = call("list", book_id=src["book_id"], cursor=0, limit=10)["items"]
        item, = items
        assert item["note_id"] == "restore-restore" and item["source"] == src
        assert call("receipt", operation_id="edit")["status"] == "committed"
    # A valid credential for another book cannot mutate an existing row.
    second = root / "reader-other"
    invoke(second, "grant", "--book-id", OTHER)
    foreign_policy = second / "fp-policy.json"
    other_cred = read_policy(foreign_policy, OTHER, BASE | {"import", "delete"})
    with server(exe, data, foreign_policy, other_cred) as call:
        assert call("delete", **mutation("foreign-delete", note_id="restore-restore",
                                         expected_revision=1))["err_code"] == "permission_denied"
        entry = dict(note_id="restore-restore", source_json=json.dumps(other_src),
                     text="denied", tags_json="[]")
        result = call("import", **mutation("foreign-replace", entries_json=json.dumps([entry]),
                                           on_conflict="replace"))
        assert result["receipts"][0]["status"] == "permission_denied"
    with server(exe, data, policy, cred) as call:
        last = call("get", note_id="restore-restore")["note"]
        assert last["state"] == "active" and last["revision"] == 1 and last["source"] == src
        assert last["body"] == "roundtrip"
    assert sha(old) == prev
    print("V-02 seven allowed operations, other book, five-operation policy, extra grants and restart verified.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("assertions required")
    start = time.perf_counter()
    parser = argparse.ArgumentParser()
    cases = parser.add_subparsers(dest="case", required=True)
    pack = cases.add_parser("V-01")
    for arg in ("notes-root", "commit", "generated", "generator", "generator-sha256", "service", "sha256"):
        pack.add_argument("--"+arg, required=True)
    grants = cases.add_parser("V-02")
    grants.add_argument("--package", required=True)
    grants.add_argument("--sha256", required=True)
    options = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as path:
            prepared = time.perf_counter()
            (stage_test if options.case == "V-01" else grant_test)(Path(path), options)
            checked = time.perf_counter()
        print("setup", prepared-start, "checks including child processes", checked-prepared,
              "directory cleanup", time.perf_counter()-checked)
    finally:
        elapsed = time.perf_counter() - start
        print(options.case, "seconds", elapsed)
    if elapsed > 10:
        raise SystemExit("deadline exceeded")
