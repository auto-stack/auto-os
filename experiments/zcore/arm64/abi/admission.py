"""PLAN-156 payload admission. Never execute a target ELF or mount a guest disk."""
import hashlib
import math
from pathlib import Path
import struct
import subprocess as sp

from profile156 import (ARM, BAD, BASE, BUNDLE, DYNAMIC, G, LD, LIBC, LOCK, P, PREFIX,
                        PROBE, ROOT_SHA, SO, STATIC, STORE, TOOLS, ab, legacy, plain,
                        read, ref, require, scope, sha, source, tree)


def _digest(paths):
    return hashlib.sha256(''.join(sha(p)+'\n' for p in paths).encode()).hexdigest()


def _tools(record):
    # Check the locked NAR inventory AND the local drivers, linker, CRT and headers.
    cc = '23jyj7s1b10awhkkilbfxsaq3g9i1gdi-gcc-wrapper-15.3.0'
    ld = 's9niqs1smi2c86ydxiibhsjb3d0j2nfn-binutils-wrapper-2.46'
    core = '3l7ygqcc6v0rbi9d4j1m6phi6sz86j98-coreutils-9.11'
    gcc = 'xkiwzypbq8hx090nlmw5cj7fa67dmp15-gcc-15.3.0'
    binutils = 'ac3ddg14dikmbbjcsdbc4jk7whpf01dk-binutils-2.46'
    dev = 'nszd9lbafzjxyzmn5gnbw528057as0h5-glibc-2.42-100-dev'
    glibc = Path(G).parent.name
    names = {cc, ld, core, gcc, binutils, dev, glibc}
    lock = plain(P/'nix-closure.json')
    require(sha(lock) == '01cb3f9273ad9c495320936142645de45b5dcf363178ee67a0651fe38498c20b',
            'Nix closure')
    inventory = {Path(e['path']).name: e['narHash'] for e in read(lock)}
    require(record == {n: inventory[n] for n in names} and
            all((STORE/n).resolve(strict=True) == STORE/n for n in names), 'Nix toolchain')
    triple = 'gcc/aarch64-unknown-linux-gnu/15.3.0'
    tools = [STORE/cc/'bin/gcc', STORE/ld/'bin/ld', STORE/gcc/'bin/gcc',
             STORE/gcc/'libexec'/triple/'cc1', STORE/binutils/'bin/ld.bfd', STORE/binutils/'bin/as',
             *(STORE/dev/'include'/h for h in ('unistd.h','pthread.h','sys/socket.h',
                                              'sys/mman.h','sys/wait.h','sys/file.h')),
             *(STORE/glibc/'lib'/f for f in ('Scrt1.o','crti.o','crtn.o','libc_nonshared.a')),
             *(STORE/gcc/'lib'/triple/f for f in ('crtbeginS.o','crtendS.o'))]
    require(_digest([*map(plain, tools), '/usr/bin/gcc', '/usr/bin/ld', '/usr/bin/as']) ==
            '2e5e4c983436b1b6dc82e35559717684d343872792186669824e29b08a31fde1', 'local tools')
    modules = sorted((TOOLS/'usr/lib/aarch64-linux-gnu/qemu').glob('*.so'))
    require(_digest(map(plain, modules)) ==
            'e361465fe811b094cbf072700443046e9c3f9a3088c8647a62834691bb48bea4', 'QEMU modules')


def _elf(path):
    data = path.read_bytes()
    require(len(data) >= 64 and data[:7] == b'\x7fELF\x02\x01\x01', 'ELF64 LE')
    kind, arch, version, entry, phoff = struct.unpack_from('<HHIQQ', data, 16)
    eh, size, count = struct.unpack_from('<HHH', data, 52)
    require(arch == 183, 'EM_AARCH64')
    require((kind, version, eh, phoff, size) == (3, 1, 64, 64, 56) and count and
            phoff+count*size <= len(data), 'ET_DYN headers')
    ph = [struct.unpack_from('<IIQQQQQQ', data, phoff+i*size) for i in range(count)]
    loads = [p for p in ph if p[0] == 1]
    align = 4096 if path.name == 'supervise' else 65536
    require([p[1] for p in loads] == [5, 6] and loads[0][2:4] == (0, 0) and
            loads[0][5] >= phoff+count*size and loads[0][6] <= loads[1][3] and
            loads[1][5] < loads[1][6], 'RX/RW loads and BSS')
    for typ, _, off, va, _, fs, ms, a in ph:
        require(off+fs <= len(data) and va+ms <= 1 << 64, 'segment bounds')
        if typ in (1, 2, 3, 7):
            require(fs <= ms and a and a & (a-1) == 0 and va % a == off % a and
                    (typ != 1 or a == align), 'PHDR alignment')
    require(entry == 0 if path.name == SO else 0 < entry < loads[0][5], 'ELF entry')
    interps = [data[p[2]:p[2]+p[5]] for p in ph if p[0] == 3]
    tls = [p[5:7] for p in ph if p[0] == 7]
    dyn = [p for p in ph if p[0] == 2]
    require(len(dyn) == 1 and dyn[0][5] % 16 == 0 and len(interps) <= 1 and
            len(tls) <= 1, 'dynamic headers')

    def mapped(va, n):
        for _, _, offset, addr, _, fs, _, _ in loads:
            if addr <= va and va+n <= addr+fs:
                return offset+(va-addr)
        raise ValueError('unmapped dynamic data')

    _, _, offset, addr, _, n, _, _ = dyn[0]
    require(mapped(addr, n) == offset, 'PT_DYNAMIC offset')
    tags = {}
    for tag, val in struct.iter_unpack('<QQ', data[offset:offset+n]):
        if not tag:
            break
        require(tag == 1 or tag not in tags, 'duplicate dynamic tag')
        tags.setdefault(tag, []).append(val)
    else:
        raise ValueError('unterminated PT_DYNAMIC')
    require(not {15, 22} & tags.keys() and tags[30] == [8] and
            tags[0x6ffffffb] == [0x8000001 if path.name in ('probe','supervise') else 1]
            and (36 in tags) == (path.name in (Path(LD).name,Path(LIBC).name)), 'dynamic flags')
    n = tags[10][0]
    offset = mapped(tags[5][0], n)
    table = data[offset:offset+n]
    require(table.startswith(b'\0') and table.endswith(b'\0'), 'DT_STRTAB')

    def strings(tag):
        return [table[pos:table.index(b'\0', pos)].decode('ascii') for pos in tags.get(tag, [])]

    text = sp.check_output(['readelf','-W','-r','--dyn-syms',path],
                           env={'LC_ALL':'C','PATH':'/usr/bin'}, text=True)
    imports, exports = set(), set()
    for line in text.splitlines():
        row = line.split()
        if len(row) >= 8 and row[0].endswith(':') and row[4] in ('GLOBAL','WEAK'):
            if row[6] != 'UND':
                exports.add(row[7].replace('@@','@'))
            elif row[4] == 'GLOBAL':
                imports.add(row[7])
    if path.name == 'supervise':
        require('R_AARCH64' not in text and not imports, 'observer relocations')
    return dict(entry=entry, phoff=phoff, phnum=count, align=align, executable=[(0, loads[0][6])],
                interpreter=interps, tls=tls, soname=strings(14), needed=strings(1),
                runpath=strings(29), imports=imports, exports=exports,
                interp_offsets=[p[2] for p in ph if p[0] == 3],
                needed_offsets=[offset+pos for pos in tags.get(1, [])],
                tlsdesc=text.count('R_AARCH64_TLSDESC'))


def _closure(root):
    names = (LD, LIBC, PROBE, BAD+'bin/probe', PREFIX+'lib/'+SO, BAD+'lib/'+SO, '/bin/supervise')
    elf = {name: _elf(root/name[1:]) for name in names}
    loader, libc = Path(LD).name, Path(LIBC).name
    interp = [LD.encode()+b'\0']

    def expect(name, interpreter, needed, soname, runpath, tls):
        e = elf[name]
        require((e['interpreter'], e['needed'], e['soname'], e['runpath'], e['tls']) ==
                (interpreter, needed, soname, runpath, tls), 'dependency/TLS '+name)

    expect('/bin/supervise', [], [], [], [], [])
    expect(LD, [], [], [loader], [], [])
    expect(LIBC, interp, [loader], [libc], [], [(40,144)])
    for sub in (PREFIX, BAD):
        main, lib = sub+'bin/probe', sub+'lib/'+SO
        expect(main, interp, [SO,libc], [], [sub+'lib:'+G], [(4,8)])
        expect(lib, [], [], [SO], [G], [(4,8)] if sub == PREFIX else [])
        require(elf[lib]['tlsdesc'] == (2 if sub == PREFIX else 0), 'DSO TLSDESC')
        require({'pthread_create@GLIBC_2.34','probe_fold','probe_slot'} <= elf[main]['imports']
                == elf[PROBE]['imports'], 'PIE imports')
        for obj, providers in ((main, (lib,LIBC,LD)), (lib, (LIBC,LD)), (LIBC, (LD,)), (LD, ())):
            missing = elf[obj]['imports'] - set().union(*(elf[p]['exports'] for p in providers))
            require(not missing, f'unresolved {obj} {sorted(missing)}')
    # Reconstruct the three deltas independently of the preparation function.
    raw = (root/PROBE[1:]).read_bytes()
    for name, pos, new in (('nointerp',elf[PROBE]['interp_offsets'][0],LD[:-1]+'0'),
                           ('nolib',elf[PROBE]['needed_offsets'][0],SO.replace('probe','xxxxx'))):
        require((root/PREFIX[1:]/'bin'/name).read_bytes() ==
                raw[:pos]+new.encode()+raw[pos+len(new):], name+' delta')
    require((root/PREFIX[1:]/'bin/wrongarch').read_bytes() == raw[:18]+b'\0\0'+raw[20:],
            'EM_NONE delta')
    return elf


def _debugfs(disk, cmd):
    return sp.check_output(['debugfs','-R',cmd,disk], stderr=sp.DEVNULL)


def _layout(root, files, disk=None):
    require(tree(root) == files, 'stage hashes '+str(root))
    dirs = {parent for name in files for parent in Path(name).parents}
    if disk is None:
        dirs.update((Path('tmp'), Path('dev')))
    require({Path('.'), *(p.relative_to(root) for p in root.rglob('*') if p.is_dir())} == dirs,
            'stage directories')
    modes = {p: '040755' for p in dirs}
    modes.update({Path(n): '100444' if n == 'marker' else '100555' for n in files})
    for name, mode in modes.items():
        require((root/name).stat().st_mode == int(mode,8), 'stage mode '+str(name))
    if disk is None:
        return
    require(disk.stat().st_size == 16 << 20 and disk.stat().st_mode == 0o100400, 'payload ext4')
    modes[Path('lost+found')] = '040700'
    for parent in dirs:
        entries = {}
        for line in _debugfs(disk, 'ls -p /'+str(parent)).decode().splitlines():
            if not line:
                continue
            _, _, mode, _, _, name, _, _ = line.split('/')
            if name not in ('.','..'):
                require(name not in entries, 'duplicate ext4 name')
                entries[name] = mode
        require(entries == {p.name: mode for p, mode in modes.items() if p != parent and
                            p.parent == parent}, 'ext4 entries '+str(parent))
    for name, digest in files.items():
        require(hashlib.sha256(_debugfs(disk, 'cat /'+name)).hexdigest() == digest, 'ext4 '+name)


def _aunix(record, prior, disk, base):
    expected = dict(prior, bundle=str(BUNDLE), payload=ref(disk))
    del expected['export']
    require(record == expected and record['sha256']['root.raw'] == ROOT_SHA, 'Aunix identity')
    for name, digest in record['sha256'].items():
        file = plain(BUNDLE/name)
        require(file.stat().st_mode == 0o100444, 'Aunix mode '+name)
        if name == 'root.raw':
            require(file.stat().st_size == 10945564672, 'Aunix disk size')
            if not base:
                continue
        require(sha(file) == digest, 'Aunix '+name)
    meta = read(BUNDLE/'manifest.json')
    src = meta['source']['sha256']
    require(meta['init'] == record['init'] and meta['system'] == 'aarch64-linux' and
            meta['root'] == '/dev/vda' and meta['profile'] == 'cosmic' and
            meta['source']['distro'] == record['distro'] and src['flake.lock'] == record['lock']
            and src['upstream/modules/desktop-cosmic.nix'] == record['desktop'] and
            src['guest.nix'] == sha(ARM/'aunix/guest.nix'), 'Aunix sources')
    for name, digest in BASE.items():
        require(sha(plain(STORE/name.removeprefix('/nix/store/'))) == digest and
                hashlib.sha256(_debugfs(BUNDLE/'root.raw','cat '+name)).hexdigest() == digest,
                'Nix runtime '+name)


def verify(m, *, base=True):
    """Admit a loaded manifest. Only skip hashing root.raw on per-boot rechecks."""
    scope()
    lock = plain(ab.P/'batch02/manifest.json')
    require(sha(lock) == m['prior'] == LOCK and m['plan'] == 156 and
            m['sources'] == source() and m['limits'] == ab.LIMITS and
            0 < m['seconds'] and math.isfinite(m['seconds']), 'source/limits/baseline')
    prior = read(lock)
    _tools(m['toolchain'])
    stage = m['stage']
    root = Path(stage['root'])
    dest = root.parent
    require(root.name == 'sfs-root' and dest.is_relative_to(P) and dest != P and
            root.resolve(strict=True) == root, 'payload root')
    gnu = tree(dest/'gnu')
    guest = {PREFIX+n: h for n,h in gnu.items()}
    require(set(guest) == DYNAMIC and len(set(guest.values())) == len(guest), 'dynamic members')
    guest.update(BASE)
    require(stage['guest'] == guest, 'guest closure')
    static = {'bin/'+n: prior['stage']['files']['bin/'+n] for n in STATIC}
    hello = static['bin/hello-ac.elf']
    require(m['hello'] == {'sha256': hello} and hello == prior['hello']['sha256'], 'Auto ELF')
    fixed = {'bin/supervise': sha(plain(dest/'supervise')), 'marker': prior['stage']['files']['marker']}
    files = {**fixed, **static, **{n[1:]: h for n,h in guest.items()}}
    vdb = {**fixed, 'bin/hello-ac.elf': hello, **gnu}
    require(stage['files'] == files and stage['vdb'] == vdb, 'SFS/vdb manifest')
    disk = plain(dest/'payload.ext4')
    _layout(root, files)
    _layout(dest/'vdb', vdb, disk)
    legacy.check_elf((root/'bin/hello-ac.elf').read_bytes(), hello)
    images = _closure(root)
    observer = (dest/'supervise').read_bytes()
    header = 'static const char files[][2][180] = {\n'
    table = bytearray()
    for path, digest in sorted(guest.items()):
        header += '{"%s","%s"},\n' % (path,digest)
        table.extend(struct.pack('180s180s',path.encode(),digest.encode()))
    require(plain(dest/'generated.h').read_bytes() == (header+'{{0},{0}}};\n').encode() and
            table+bytes(360) in observer and all(h.encode()+b'\0' in observer for h in static.values()),
            'observer file table')
    _aunix(m['aunix'], prior['aunix'], disk, base)
    return images
