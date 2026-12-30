"""Pinned, relocatable PLAN-156 inputs."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ARM = HERE.parent
sys.path.insert(0, str(ARM))
import common as ab
import check as legacy
from common import sha, read, write, require
from replay153 import LOCK

P = Path.home() / 'autostack/plan-artifacts/plan-156/auto-os'
TOOLS = P / 'tools'
STORE = P / 'root-nix/store'
G = '/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib'
LD = G + '/ld-linux-aarch64.so.1'
LIBC = G + '/libc.so.6'
BASE = {
    LD: '59c7c3632ea58c57300ce9a0aed04afec1b236d0d1609af1b38859b62cc60b08',
    LIBC: 'd9dd89e0d66017fca3aa229cfe311b5ff819c03a691c844749185d0c07043868',
}
SO = 'libos156probe.so.1'
PREFIX = '/run/os153/'
PROBE = PREFIX + 'bin/probe'
BAD = PREFIX + 'bad/'
DYNAMIC = {PROBE, BAD+'bin/probe', PREFIX+'lib/'+SO, BAD+'lib/'+SO,
           *(PREFIX+'bin/'+n for n in ('wrongarch','nointerp','nolib'))}
STATIC = ('hello-ac.elf','extra','stderr','exit7','fault')
BUNDLE = STORE / '04b0kbv9n7jplm5cr87vh4x3ia5fxprl-os103-cosmic'
ROOT_SHA = '99dcd4f76cb6e667a4fc6d71db20250cf0976cd964dadc0c24c3fc4635669236'
SUITE = 'hello load nointerp wrongarch nolib tls badtls threads futex wait adopt uds rights map lock joint lifetime'.split()
CASES = [(key, mode, 'full' if i < 5 else case) for i, (key,mode,case) in enumerate(ab.CASES)]


def scope():
    os.umask(0o077)
    require(P.resolve(strict=True) == P and P.stat().st_uid == os.getuid() and
            P.stat().st_mode & 0o777 == 0o700, 'private plan root')
    require(sha(TOOLS/'usr/bin/qemu-system-aarch64') == ab.QEMU_SHA and
            sha(TOOLS/'usr/bin/qemu-img') == ab.IMG_SHA, 'QEMU/IMG')


def fresh(path):
    require(path != P and path.is_relative_to(P) and path.parent.resolve(strict=True) == path.parent
            and path.name not in ('', '.', '..'), 'outside plan scope')
    path.mkdir(mode=0o700)
    return path


def plain(path):
    require(path.resolve(strict=True) == path and path.is_file(), f'unsafe file {path}')
    return path


def tree(root):
    require(root.resolve(strict=True) == root and root.is_dir(), f'unsafe tree {root}')
    files = {}
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink(), f'link {p}')
        if not p.is_dir():
            files[str(p.relative_to(root))] = sha(plain(p))
    return files


def source():
    return {**tree(HERE/'guest'), 'sha256.h': sha(ARM/'native/sha256.h')}


def mutate(data, name):
    if name == 'wrongarch':
        require(data[18:20] == b'\xb7\0', 'AArch64')
        return data[:18] + b'\0\0' + data[20:]
    old, new = ((LD, LD[:-1]+'0') if name == 'nointerp' else (SO, SO.replace('probe','xxxxx')))
    buf = bytearray(data)
    offset = buf.index(old.encode()+b'\0')
    buf[offset:offset+len(old)] = new.encode()
    return bytes(buf)


def ref(path):
    return {'path':str(path),'sha256':sha(plain(path))}


def transform(obj, save):
    if isinstance(obj, dict):
        return {k:transform(v,save) for k,v in obj.items()}
    if isinstance(obj, list):
        return [transform(v,save) for v in obj]
    if isinstance(obj, str):
        if save and obj.startswith(str(P)+'/'):
            return '@plan/'+str(Path(obj).relative_to(P))
        if not save and obj.startswith('@plan/'):
            path = P / obj[6:]
            require(path.is_relative_to(P) and '..' not in path.parts, 'unsafe reference')
            return str(path)
    return obj


def load(path):
    require(plain(path).is_relative_to(P), 'manifest outside plan')
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), 'duplicate field')
        return dict(pairs)
    data = json.loads(path.read_bytes(),object_pairs_hook=unique)
    return transform(data,False)
