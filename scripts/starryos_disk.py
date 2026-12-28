"""Install a verified StarryOS package on a private copy of the K-01 Alpine disk."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

BASE = 'fa10d5b080ab2ace86d63ecae5d1d42f09fae90ed0e3951f0282bb345a08d50e'
QEMU_IMG = 'dbdcc219f59d18686a5a4e569206916b6b8d1be188f9adf320251372518d1db3'
OVERLAY = 'opt/k03b/overlay.sha256'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def plain(path):
    # debugfs reads commands from stdin. Neither path may introduce new tokens.
    if not re.fullmatch(r'/[a-zA-Z0-9_./+-]+', str(path)) or path.resolve() != path:
        raise ValueError(f'expected plain absolute path: {path}')
    return path


def regular(path):
    if not plain(path).is_file() or path.stat().st_nlink != 1:
        raise ValueError(f'expected a regular file with one link: {path}')


def verify(path, digest):
    regular(path)
    if sha(path) != digest:
        raise ValueError(f'changed input: {path}')


def commands(root, entries):
    lines = []
    files = set()
    dirs = {'/', '/opt', '/usr', '/usr/local'}
    for e in entries:
        name = e['path']
        dst = Path('/') / name
        if (str(dst) != '/' + name or '..' in dst.parts or dst.name == 'k03-shell'
                or (name.startswith('opt/k03/') and name != 'opt/k03/SHA256SUMS'
                    and not name.startswith('opt/k03/sw/'))):
            raise ValueError(f'invalid guest path: {name}')
        if str(dst) in dirs or str(dst) in files or any(str(p) in files for p in dst.parents):
            raise ValueError(f'duplicate or conflicting target: {name}')
        if e['mode'] not in ('0444', '0555'):
            raise ValueError(f'invalid guest mode: {name}')
        src = root / name
        regular(src)
        files.add(str(dst))
        for parent in reversed(dst.parents):
            if str(parent) not in dirs:
                dirs.add(str(parent))
                lines.append(f'mkdir {parent}')
        lines.extend([f'write {src} {dst}', f'set_inode_field {dst} mode 010{e["mode"]}'])
    if '/' + OVERLAY not in files or '/opt/k03b/k03b-desktop' not in files:
        raise ValueError('missing overlay or installed desktop')
    return lines


def debugfs(disk, lines, *, write=False):
    args = ['debugfs', *(['-w'] if write else []), '-f', '-', disk]
    r = subprocess.run(args, input='\n'.join(lines) + '\n', env=dict(os.environ, LC_ALL='C'),
                       text=True, capture_output=True, check=True)
    # debugfs can exit zero even after command failures.
    errors = [s for s in r.stderr.splitlines() if not s.startswith('debugfs ')]
    if errors:
        raise RuntimeError(f'debugfs: {errors[:4]}')
    return r.stdout


def check_disk(disk, entries, tmp):
    # Use a second, read-only debugfs process. Unprivileged dump -p cannot chown.
    lines = []
    for i, e in enumerate(entries):
        lines.extend([f'stat /{e["path"]}', f'dump /{e["path"]} {tmp / str(i)}'])
    output = debugfs(disk, lines)
    modes = re.findall(r'^Inode:\s+\d+\s+Type:\s+regular\s+Mode:\s+([0-7]+)', output, re.M)
    if len(modes) != len(entries):
        raise ValueError('incomplete guest inode list')
    for i, e in enumerate(entries):
        src = tmp / str(i)
        if (modes[i] != e['mode'] or src.stat().st_size != e['size']
                or sha(src) != e['sha256']):
            raise ValueError(f'guest readback mismatch: {e["path"]}')
        if e['path'] == OVERLAY:
            src.rename(disk.parent / 'overlay.sha256')


def assemble(root, entries, alpine, k01, out):
    """Use the package verifier's complete guest file list. Publish only a new disk."""
    if plain(out).exists():
        raise ValueError(f'existing output: {out}')
    if root in out.parents or k01 in out.parents:
        raise ValueError(f'output inside input: {out}')
    regular(alpine)
    tool = k01 / 'tools/usr/bin/qemu-img'
    verify(tool, QEMU_IMG)
    lines = commands(root, entries)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix='.starryos-') as scratch:
        tmp = Path(scratch)
        d = tmp / 'disk'
        d.mkdir(mode=0o700)
        disk = d / 'base.img'
        shutil.copyfile(alpine, disk)
        verify(disk, BASE)
        if debugfs(disk, lines, write=True).count('Allocated inode:') != len(entries):
            raise RuntimeError('incomplete debugfs installation')
        disk.chmod(0o400)
        check_disk(disk, entries, tmp)
        (d / 'image.sha256').write_text(
            f'{sha(disk)}  base.img\n{sha(d / "overlay.sha256")}  overlay.sha256\n')
        lib = str(tool.parent.parent / 'lib/x86_64-linux-gnu')
        subprocess.run([tool, 'create', '-f', 'qcow2', '-F', 'raw', '-b', 'base.img', 'user.qcow2'],
                       cwd=d, check=True, env=dict(os.environ, LD_LIBRARY_PATH=lib, QEMU_MODULE_DIR=lib+'/qemu'))
        d.rename(out)
