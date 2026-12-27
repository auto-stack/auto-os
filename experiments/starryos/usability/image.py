#!/usr/bin/env python3
"""Stage a checked private base and an initially empty persistent qcow2 user disk."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
BASE = '2b797df9aeb354765bd9365b2f178e4c7d03885fe28aa5bf29f377f5c97f4ba4'
REGISTRY = '630e4656c89f75fa5f85bad31100a3aed992b14fcf6dc06e266adf0c156048b1'
QEMU_IMG = 'dbdcc219f59d18686a5a4e569206916b6b8d1be188f9adf320251372518d1db3'


def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def plain(p):
    if (not re.fullmatch(r'/[a-zA-Z0-9_./+-]+', str(p)) or '..' in p.parts
            or p.resolve() != p or p.is_symlink()):
        raise ValueError(f'expected plain absolute path: {p}')
    return p


def verify(p, digest):
    if not plain(p).is_file() or sha(p) != digest:
        raise ValueError(f'missing or changed input: {p}')


def files_for(registry, desktop, desktop_sha256):
    manifest = registry / 'SHA256SUMS'
    verify(manifest, REGISTRY)
    files = {'test_runner.sh': HERE / 'guest-init.sh', 'opt/k03b/user-session.sh': HERE / 'user-session.sh'}
    for line in manifest.read_text().splitlines():
        digest, name = line.split('  ')
        p = registry / name
        if not p.is_relative_to(registry):
            raise ValueError(name)
        verify(p, digest)
        files['opt/k03b/' + name] = p
    if desktop is not None or desktop_sha256 is not None:
        if not desktop or not desktop_sha256:
            raise ValueError('require both desktop and its SHA-256')
        verify(desktop, desktop_sha256)
        files['opt/k03b/k03b-desktop'] = desktop
    return files


def add_menus(stage, tmp, files):
    """Create only derived menu copies. Verify the original frozen D06 inputs."""
    manifest = stage / 'SHA256SUMS'
    verify(manifest, '9532a77362ef682a2ac75483263b358b9ec997ba534181d6ce96f20471d3cfc5')
    hashes = {p: h for h, p in (s.split('  ') for s in manifest.read_text().splitlines())}
    original = b'\nExec=/run/current-system/sw/bin/ui-desktop '
    for app in ('config', 'counter', 'explorer', 'launcher', 'notes', 'term'):
        name = f'autonix-{app}-independent.desktop'
        rel = 'share/applications/' + name
        source = stage / 'payload' / rel
        verify(source, hashes[rel])
        raw = source.read_bytes()
        if raw.count(original) != 1:
            raise ValueError(f'unexpected application entry: {app}')
        dest = tmp / name
        dest.write_bytes(raw.replace(original, b'\nExec=/opt/k03b/k03b-desktop ', 1))
        files['opt/k03b/launcher-menu/' + name] = dest


def inject(files, disk):
    commands, dirs = [], {'/', '/opt'}
    for name, src in sorted(files.items()):
        dst = Path('/') / name
        for parent in reversed(dst.parents):
            if str(parent) not in dirs:
                commands.append(f'mkdir {parent}')
                dirs.add(str(parent))
        commands.append(f'write {plain(src)} {dst}')
        mode = '0100555' if name.endswith(('.sh', '/k03b-desktop')) else '0100444'
        commands.append(f'set_inode_field {dst} mode {mode}')
    r = subprocess.run(['debugfs', '-w', '-f', '-', disk], input='\n'.join(commands) + '\n',
                       text=True, capture_output=True, check=True)
    errors = [s for s in r.stderr.splitlines() if not s.startswith('debugfs ')]
    if errors or r.stdout.count('Allocated inode:') != len(files):
        raise RuntimeError(f'debugfs: {errors[:4]} {r.stdout[-160:]}')


def build(source, registry, k01, out, desktop=None, desktop_sha256=None, stage=None):
    if plain(out).exists():
        raise ValueError(f'existing output: {out}')
    if not plain(source).is_file():
        raise ValueError(f'missing source: {source}')
    q = k01 / 'tools/usr'
    tool = q / 'bin/qemu-img'
    verify(tool, QEMU_IMG)
    files = files_for(registry, desktop, desktop_sha256)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix='.k03b-') as tmp:
        d = Path(tmp) / 'disk'
        d.mkdir(mode=0o700)
        if desktop:
            if not stage:
                raise ValueError('the installed desktop requires --stage for the session menu')
            add_menus(stage, Path(tmp), files)
        disk = d / 'base.img'
        shutil.copyfile(source, disk)
        verify(disk, BASE)
        receipt = ''.join(f'{sha(v)}  {k}\n' for k, v in sorted(files.items()))
        (d / 'overlay.sha256').write_text(receipt)
        files['opt/k03b/overlay.sha256'] = d / 'overlay.sha256'
        inject(files, disk)
        disk.chmod(0o400)
        (d / 'image.sha256').write_text(f'{sha(disk)}  base.img\n{sha(d / "overlay.sha256")}  overlay.sha256\n')
        lib = str(q / 'lib/x86_64-linux-gnu')
        subprocess.run([tool, 'create', '-f', 'qcow2', '-F', 'raw', '-b', 'base.img', 'user.qcow2'],
                       cwd=d, check=True, env=dict(os.environ, LD_LIBRARY_PATH=lib, QEMU_MODULE_DIR=lib+'/qemu'))
        d.rename(out)
    print(f'prepared {out} from {BASE}, {len(files)} files, desktop={"custom" if desktop else "control"}')


if __name__ == '__main__':
    start = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('source', 'registry', 'k01', 'out'):
        parser.add_argument(key, type=Path)
    parser.add_argument('--desktop', type=Path)
    parser.add_argument('--desktop-sha256')
    parser.add_argument('--stage', type=Path, help='frozen K-03A stage directory')
    build(**vars(parser.parse_args()))
    print(f'preparation elapsed={time.monotonic()-start:.3f}s')
