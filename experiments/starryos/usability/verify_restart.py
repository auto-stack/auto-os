#!/usr/bin/env python3
"""Check a pair of closed K-03B sessions. Screen contents still need human review."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import time


def require(value, desc):
    if not value:
        raise ValueError(desc)


def facts(run, *, writing):
    raw = (run / 'serial.log').read_text(errors='replace')
    require((run / 'exit-code').read_text().strip() == '0', f'{run}: QEMU exit')
    require(raw.count('K03B_INIT pid=') == raw.count('K03B_SESSION desktop=') == 1,
            f'{run}: session count')
    require('K03B_CLOSED rc=0' in raw and 'K03B_FAIL stage=' not in raw,
            f'{run}: session close')
    require('K03B_USER uid=1000(auto) gid=1000(auto)' in raw, f'{run}: user')
    for role in ['config', 'desktop', 'rq', 'weston']:
        match = re.search(rf'K03B_WAIT role={role} pid=(\d+) rc=(\d+)', raw)
        require(match, f'{run}: missing wait for {role}')
        status = int(match[2])
        idle = role == 'rq' and 'K03B_RQ_IDLE_STOP' in raw
        require(status == (143 if role == 'config' or idle else 0), f'{run}: {role} exit {status}')
    args = shlex.split((run / 'argv').read_text())
    drives = [s for s in args if s.startswith('id=disk0,')]
    require(len(drives) == 1 and drives[0].startswith('id=disk0,if=none,format=qcow2,file=/')
            and 'snapshot' not in drives[0] and '-snapshot' not in args, f'{run}: persistent disk')
    events = [json.loads(s) for s in (run / 'events.jsonl').read_text().splitlines()]
    actions = [json.loads(s) for s in (run / 'actions.jsonl').read_text().splitlines()]
    names = [e['frame'] for e in events]
    require(events and len(set(names)) == len(events) and names == [a['frame'] for a in actions],
            f'{run}: incomplete QMP record')
    start, end = [float((run / key).read_text()) for key in ('started', 'ended')]
    for e in events:
        name = e['frame']
        require(name == Path(name).name and name.endswith('.png') and e['run'] == run.name,
                f'{run}: bad frame name')
        require(start < e['time_ns'] / 1e9 < end, f'{run}: frame outside session')
        require(hashlib.sha256((run / name).read_bytes()).hexdigest() == e['sha256'],
                f'{run}: frame digest {name}')
    # The writer may hash a newly created empty note before pressing Save.
    # Compare its last committed state. Require every read-side measurement
    # to agree, including the one before the application is reopened.
    hashes = {}
    for p in ('.local/share/autoos/notes/inbox.db', '.config/autoos/apps/desktop/config.at', 'proof.txt'):
        path = re.escape('/home/auto/' + p)
        observed = re.findall(r'(?m)^([0-9a-f]{64})  ' + path + r'\s*$', raw)
        require(observed and (writing or len(set(observed)) == 1), f'{run}: missing or inconsistent SHA-256 for {p}')
        require(re.search(r'(?m)^-rw-------\s+1\s+1000\s+1000\s+.*' + path, raw),
                f'{run}: private file owner {p}')
        hashes[p] = observed[-1]
    require('{"value":{"dock_position":"top"},"meta":' in raw, f'{run}: config GET')
    print(run.name, f'{end - start:.3f}s', f'{len(events)} frames', hashes)
    return drives[0], start, end, hashes


def candidate(run, pin):
    """Bind both captures to the external distro lock, not a self-reported ID."""
    require(json.loads((run / 'candidate.json').read_bytes()) == pin, f'{run}: candidate lock')
    manifest = (run / 'manifest.json').read_bytes()
    require(hashlib.sha256(manifest).hexdigest() == pin['manifest_sha256'], f'{run}: manifest')
    files = {e['path']: e['sha256'] for e in json.loads(manifest)['entries']}
    require(len(files) == pin['files'] and
            files.get('rootfs/opt/k03b/k03b-desktop') == pin['desktop_sha256'], f'{run}: desktop')
    overlay = hashlib.sha256((run / 'overlay.sha256').read_bytes()).hexdigest()
    require(files.get('rootfs/opt/k03b/overlay.sha256') == overlay, f'{run}: overlay')
    boot = (run / 'boot.sha256').read_text().splitlines()
    for key in ['kernel.efi', 'firmware/x64/code.fd', 'firmware/x64/vars.fd']:
        require(any(line.startswith(files['boot/' + key] + '  ') for line in boot), f'{run}: {key}')
    raw = (run / 'serial.log').read_text(errors='replace')
    for receipt in ('K03B_INSTALLED source=bundle', 'K03B_DESKTOP_MODE=installed'):
        require(raw.count(receipt) == 1, f'{run}: {receipt}')


def verify(first, second, lock=None):
    if lock:
        pin = json.loads(lock.read_bytes())
        for run in (first, second):
            candidate(run, pin)
        print('verified StarryOS candidate', pin['sha256'])
    a, b = facts(first, writing=True), facts(second, writing=False)
    require(a[0] == b[0] and a[2] < b[1], 'expected sequential boots of the same disk')
    for name in ['image.sha256', 'overlay.sha256', 'boot.sha256']:
        require((first / name).read_bytes() == (second / name).read_bytes(), f'changed {name}')
    require(a[3] == b[3], 'user data differs across boots')
    print('same disk, separate boots, matching user data and config service readback')


if __name__ == '__main__':
    start = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first', type=Path)
    parser.add_argument('second', type=Path)
    parser.add_argument('--candidate-lock', type=Path)
    args = parser.parse_args()
    verify(args.first, args.second, args.candidate_lock)
    print(f'audit elapsed={time.monotonic()-start:.6f}s')
