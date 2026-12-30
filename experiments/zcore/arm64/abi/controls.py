"""PLAN-156 V-01/V-14. Replay sealed evidence without running a guest.

Keep the real cwd and inode checks. An in-memory copy supplies the capture
bytes for the same paths. Only unchanged read-only disks are memoized, after
their per-boot SHA and inode checks in an unmodified acceptance pass.
"""
import argparse
from array import array
import hashlib
import io
import json
from pathlib import Path
import re
import time
from unittest.mock import patch

from profile156 import (CASES, LOCK, P, PREFIX, SO, ab, fresh, legacy, load, plain,
                        require, scope, sha, transform, write)
import input_controls
import repair_controls
import stack_check
import verify156


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, indent=2)+'\n').encode()


def identity(path):
    s = plain(path).stat()
    return s.st_dev, s.st_ino, s.st_mode, s.st_nlink, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def snapshot(files, hits):
    class Copy(type(Path())):
        def read_bytes(self):
            hits.add(self)
            return files[self]

        def read_text(self, *args, **kwargs):
            with io.TextIOWrapper(io.BytesIO(self.read_bytes()), *args, **kwargs) as stream:
                return stream.read()
    return Copy


def channels(raw):
    """Index the original byte positions. No frame boundary is regenerated."""
    positions = {'serial.log': array('I'), 'kernel.log': array('I')}
    channel = positions['serial.log']
    for i, byte in enumerate(raw):
        if byte == 2:
            channel = positions['kernel.log']
        elif byte == 3:
            channel = positions['serial.log']
        else:
            channel.append(i)
    return positions


def edit_raw(raw, positions, start, end, replacement):
    # Keep intervening delimiters and bytes from the opposite channel.
    require(not {2, 3}.intersection(replacement), 'PL011 control in replacement')
    altered = bytearray()
    cursor = 0
    for i, pos in enumerate(positions[start:end]):
        altered.extend(raw[cursor:pos])
        altered.extend(replacement[i:i+1])
        cursor = pos+1
    altered.extend(replacement[end-start:])
    altered.extend(raw[cursor:])
    return bytes(altered)


class Replay:
    def __init__(self, manifest, root, out):
        self.m = load(manifest)
        self.digest = sha(manifest)
        self.root, self.out = root, out
        self.cases = {label: (mode, case) for label, mode, case in CASES}
        self.disks = {root/label/name for label, mode, _ in CASES
                      for name in ab.media(self.m, label, mode)}
        self.cache, self.files, self.positions, self.results = {}, {}, {}, {}
        self.hits = set()
        self.copy = snapshot(self.files, self.hits)(root)

    def checked_sha(self, path):
        if isinstance(path, type(self.copy)) and path in self.files:
            return digest(path.read_bytes())
        if path not in self.disks:
            return sha(path)
        ident = identity(path)
        if path not in self.cache:
            value = sha(path)
            require(identity(path) == ident, 'disk changed during checksum')
            self.cache[path] = (ident, value)
        expected, value = self.cache[path]
        require(ident == expected, 'disk changed after checksum')
        return value

    def positive(self):
        require(self.m['zcore']['variant'] == 'c', 'unsealed patch series')
        write(self.out/'inputs.json', input_controls.verify(self.m))
        # Normal Path objects first. The subsequent copy pass is not allowed
        # to introduce an unchecked disk, even if it has an identical name.
        verify156.suite(self.m, self.digest, self.root, 'full')
        require(self.cache.keys() == self.disks, 'unverified media')
        paths = [self.root/'suite.json']
        for label, mode, _ in CASES:
            paths.extend(self.root/label/n for n in ('process.json', *ab.logs(self.m,mode)))
        self.files.update({p: plain(p).read_bytes() for p in paths})
        self.index = {str(p.relative_to(self.root)): digest(data) for p,data in self.files.items()}
        self.index.update({str(p.relative_to(self.root)): h for p,(_,h) in self.cache.items()})
        self.seal = digest(encode(self.index))
        verify156.suite(self.m, self.digest, self.copy, 'full')
        require(self.files.keys() <= self.hits, 'incomplete isolated replay')
        self.batch = json.loads(self.files[self.root/'suite.json'])['batch']
        write(self.out/'accepted.json', dict(manifest=self.digest, run=transform(str(self.root),True),
                                            index=self.index, sha256=self.seal))

    def record(self, label):
        return json.loads(self.files[self.root/label/'process.json'])

    def child(self, case, label='cold1'):
        rows = re.findall(rb'OS156_RESULT case='+case.encode()+rb' child=(\d+) ',
                          self.files[self.root/label/'serial.log'])
        require(len(rows) == 1, 'ambiguous result '+case)
        return rows[0]

    def replay(self, label):
        if not label:
            verify156.suite(self.m, self.digest, self.copy, 'full')
            return
        # Only this round changed. Re-parse it, then compare its identity and
        # time interval against every other already verified process record.
        r = verify156.one(self.m, self.digest, self.copy/label, label, *self.cases[label],
                          batch=self.batch)
        seen, last = set(), 0
        for other in self.cases:
            last = legacy.distinct(seen, last, r if other == label else self.record(other))

    def reject(self, key, reason, label, changes, detail):
        start = time.monotonic()
        require(key not in self.results and changes, 'empty or duplicate control '+key)
        old = {p:self.files[p] for p in changes if p in self.files}
        delta = {str(p.relative_to(self.root)):digest(b) for p,b in changes.items()}
        require(all(self.index[n] != h for n,h in delta.items()), 'unchanged input '+key)
        new_seal = digest(encode({**self.index, **delta}))
        require(new_seal != self.seal, 'unchanged index')
        self.hits.clear()
        self.files.update(changes)
        try:
            try:
                self.replay(label)
            except ValueError as err:
                if str(err) != reason:
                    raise AssertionError(f'{key}: expected {reason}, saw {err}') from err
                actual = str(err)
            else:
                raise AssertionError('accepted '+key)
            require(changes.keys() <= self.hits, 'unread change '+key)
        finally:
            for p in changes:
                self.files.pop(p)
            self.files.update(old)
        result = dict(round=label, expected=reason, rejected=actual, seconds=time.monotonic()-start,
                      detail=detail, changed=delta, index_sha256=new_seal)
        self.results[key] = result
        write(self.out/(key+'.json'), result)
        print(key, actual, f'{result["seconds"]:.6f}', flush=True)

    def process(self, key, reason, edit, label='cold1'):
        r = self.record(label)
        edit(r)
        before = self.record(label)
        # JSON true and 1 compare equal in Python but are different QMP types.
        changed = {k:v for k,v in r.items() if k not in before or encode(v) != encode(before[k])}
        require(changed, 'process mutation had no effect '+key)
        self.reject(key, reason, label, {self.root/label/'process.json':encode(r)}, changed)

    def replace(self, key, reason, name, old, new, label='cold1', *, whole=False):
        d = self.root/label
        source = self.files[d/name]
        require(old and old != new and source.count(old) == 1, 'ambiguous input '+key)
        start = source.index(old)
        changes = {d/name:source.replace(old,new,1)}
        raw = d/'serial.raw'
        if raw in self.files and name in ('serial.log','kernel.log'):
            if raw not in self.positions:
                self.positions[raw] = channels(self.files[raw])
            changes[raw] = edit_raw(self.files[raw], self.positions[raw][name],
                                    start, start+len(old), new)
        # Re-seal every changed log. legacy.verify_capture independently
        # splits the modified raw capture and compares both channel files.
        r = self.record(label)
        for path, data in changes.items():
            r['logs'][path.name] = digest(data)
        changes[d/'process.json'] = encode(r)
        self.reject(key, reason, None if whole else label, changes,
                    dict(file=name, offset=start, old_hex=old.hex(), new_hex=new.hex()))

    def regex(self, key, reason, name, pattern, edit, label='cold1'):
        data = self.files[self.root/label/name]
        rows = list(re.finditer(pattern, data, re.M))
        require(len(rows) == 1, 'ambiguous match '+key)
        self.replace(key, reason, name, rows[0][0], edit(rows[0]), label)

    def output(self, key, reason, case, edit, label='cold1', stream='stdout'):
        """Modify decoded bytes, retaining the stream's original record sizes."""
        serial = self.files[self.root/label/'serial.log']
        start = serial.index(b'OS156_CASE case='+case.encode()+b' ')
        part = serial[start:serial.index(b'OS156_RESULT case='+case.encode()+b' ',start)]
        rows = list(re.finditer(b'OS156_IO '+stream.encode()+rb' (\d+) ([a-f0-9]+)', part))
        data = b''.join(bytes.fromhex(m[2].decode()) for m in rows)
        edited = edit(data)
        require(data and len(data) == len(edited), 'control changes stream size '+key)
        new = bytearray(part)
        for m in rows:
            offset = int(m[1])
            new[m.start(2):m.end(2)] = edited[offset:offset+len(m[2])//2].hex().encode()
        self.replace(key, reason, 'serial.log', part, bytes(new), label)


def reply(record, command):
    request, = (p for p in record['qmp'] if p.get('execute') == command)
    response, = (p for p in record['qmp'] if p.get('id') == request['id'] and 'return' in p)
    return response


def flip(value):
    return ('0' if value[0] != '0' else '1') + value[1:]


def process_controls(c):
    for key, change in (('omit-round', lambda rows: rows.pop(3)),
                        ('duplicate-round', lambda rows: rows.append(rows[3]))):
        path = c.root/'suite.json'
        suite = json.loads(c.files[path])
        change(suite['cases'])
        c.reject(key, 'wrong suite', None, {path:encode(suite)}, suite['cases'])
    other = c.record('cold2')
    c.process('wrong-manifest', 'wrong run', lambda r:r.update(manifest=LOCK))
    c.process('cross-batch', 'wrong batch', lambda r:r.update(batch_id=flip(r['batch_id'])),
              'linux')
    # A foreign process with the same manifest cannot be rescued by editing
    # just the batch ID. Its QMP and guest nonce must match the reserved slot.
    path = c.root/'suite.json'
    suite = json.loads(c.files[path])
    tokens = suite['batch']['tokens']
    tokens['linux'] = flip(tokens['linux'])
    c.reject('foreign-challenge', 'wrong batch challenge', None,
             {path:encode(suite)}, tokens['linux'])
    c.process('qmp-round', 'QMP round',
              lambda r:reply(r,'query-name')['return'].update(name='os153-'+other['token']))
    c.process('qmp-id', 'QMP reply ID',
              lambda r:reply(r,'cont').update(id=flip(reply(r,'cont')['id'])))
    c.process('qmp-peer', 'QMP peer', lambda r:r['peer'].__setitem__(0,other['pid']))
    c.process('qmp-presence', 'QMP KVM', lambda r:reply(r,'query-kvm')['return'].update(present=1))
    c.process('kvm-disabled', 'QMP KVM', lambda r:reply(r,'query-kvm')['return'].update(enabled=False))
    c.process('tcg-enabled', 'QMP KVM', lambda r:reply(r,'query-kvm')['return'].update(enabled=True),
              'reference')

    def reuse(r):
        r['peer'][0] = r['pid'] = other['pid']

    c.process('reuse-pid', 'reused pid', reuse)
    c.process('base-change', 'Aunix base', lambda r:r.update(base_after=flip(r['base_after'])), 'linux')
    c.process('backing-file', 'wrong qcow2 backing',
              lambda r:r['overlay'].update({'backing-filename':'/wrong/root.raw'}), 'linux')
    c.process('timeout', 'failed boot', lambda r:r.update(timeout=True))
    c.process('qemu-exit', 'incomplete run', lambda r:r.update(returncode=-9))
    c.process('late-observer', 'observer after shutdown',
              lambda r:r.update(observer_end=r['guest']+1), 'linux')
    c.process('late-ready', 'challenge timing',
              lambda r:r.update(ready=r['observer_end']+1), 'wrong-disk')
    c.process('digest-overrun', 'digest timing',
              lambda r:r.update(digest_time=r['elapsed']), 'linux')
    for stage, budget in [('handshake','qmp'),('guest','kvm'),('cleanup','cleanup')]:
        c.process('over-'+stage, 'cleanup timeout' if stage=='cleanup' else 'incomplete run',
                  lambda r:r.update({stage:ab.LIMITS[budget]+1}))
    source = c.root/'wrong-disk/external.img'
    disk = plain(source).read_bytes()
    require(digest(disk) == c.m['zcore']['swapped']['sha256'], 'wrong swapped disk')
    c.reject('swapped-drive', 'external.img', 'cold1', {c.root/'cold1/external.img':disk},
             'wrong-disk/external.img')


def log_controls(c):
    serial, kernel = 'serial.log', 'kernel.log'
    c.replace('guest-replay', 'supervisor start, nonce or marker', serial,
              b'OS156_START nonce='+c.record('cold1')['token'].encode(),
              b'OS156_START nonce='+c.record('cold2')['token'].encode())
    c.replace('pl011-replay', 'PL011 replay', 'serial.raw', b'OS153_READY', b'OS153_READZ')
    c.replace('linux-power', 'missing or unordered: reboot: Power down', serial,
              b'reboot: Power down', b'reboot: Power lost', 'linux')
    c.replace('shutdown', 'missing or unordered: shutdown...', kernel,
              b'shutdown...', b'shutdowX...')
    for stream in ('stdout','stderr'):
        field = stream.encode()+b'_eof='
        c.regex(stream+'-eof', 'hello result, stream length or EOF', serial,
                rb'OS156_RESULT case=hello [^\n]+', lambda m:m[0].replace(field+b'1',field+b'0'))
    c.regex('hello-exit', 'hello static result', serial, rb'OS156_RESULT case=hello [^\n]+',
            lambda m:m[0].replace(b'status=0 rc=0', b'status=256 rc=1'))
    c.regex('omitted-case', 'wrongarch executable', serial, rb'OS156_CASE case=wrongarch [^\n]+\n',
            lambda m:b'')
    c.regex('duplicate-case', 'load executable', serial,
            rb'OS156_CASE case=hello [^\n]+\nOS156_IO stdout [^\n]+\nOS156_RESULT case=hello [^\n]+\n',
            lambda m:m[0]*2)
    c.regex('duplicate-end', 'extra supervisor records', serial, rb'OS156_END nonce=[^\n]+\n',
            lambda m:m[0]*2)
    c.regex('exec-errno', 'nointerp exec errno', serial,
            rb'OS156_EXEC child='+c.child('nointerp')+rb' errno=2 ', lambda m:m[0][:-2]+b'8 ')


def event_controls(c):
    """Corrupt one relationship at a time, leaving every other oracle active."""
    kernel = 'kernel.log'
    pid = c.child('hello')
    c.replace('kernel-exit', 'exit status', kernel, b'OS153_EXIT pid='+pid+b' code=0',
              b'OS153_EXIT pid='+pid+b' code=1')
    c.regex('conflicting-exit', 'exit status', kernel,
            rb'^[^\n]*\] OS153_EXIT pid='+pid+rb' code=0\r?\n',
            lambda m:m[0]+m[0].replace(b'code=0', b'code=1'))
    c.regex('raw-exit', 'exit syscall', kernel,
            rb'OS156_CALL pid='+pid+rb' thread=\d+ nr=94 args=\[0,', lambda m:m[0][:-2]+b'1,')
    c.regex('static-write', 'static write syscall', kernel,
            rb'OS156_RET pid='+c.child('stderr','stderr')+rb' thread=\d+ nr=64 result=Ok\(1\)',
            lambda m:m[0].replace(b'Ok(1)', b'Ok(0)'), 'stderr')
    c.regex('static-exit', 'static exit syscall', kernel,
            rb'OS156_CALL pid='+c.child('exit7','exit7')+rb' thread=\d+ nr=93 args=\[7,',
            lambda m:m[0][:-2]+b'6,', 'exit7')
    pid = c.child('load')
    c.regex('raw-exec', 'exec syscall', kernel,
            rb'OS156_RET pid='+pid+rb' thread=\d+ nr=221 result=Ok\(0\)',
            lambda m:m[0].replace(b'Ok(0)',b'Err(ENOENT)'))
    lib = (PREFIX+'lib/'+SO).encode()
    alternative = lib.replace(b'probe',b'xxxxx')
    c.regex('mapped-file', 'mapped library source', kernel,
            rb'OS156_MAP pid='+pid+rb' path='+re.escape(lib)+rb' addr=[^\n]+ prot=5',
            lambda m:m[0].replace(lib,alternative))
    c.output('linux-maps', 'mapping source '+alternative.decode(), 'load',
             lambda data:data.replace(lib,alternative), 'linux', 'maps')


    c.output('tls-value','shared-DSO TLS contamination','tls',
             lambda data:re.sub(rb'(?m)^(after .* )400$',rb'\g<1>402',data,count=1))
    c.output('wake-count','futex wake count or wait return','futex',
             lambda data:re.sub(rb'(?m)^(wake 0 .* 29 )1 0 0$',rb'\g<1>0 0 0',data,count=1))
    c.regex('raw-mask','wake counts and masks',kernel,
            rb'OS156_CALL pid='+c.child('futex')+rb' thread=\d+ nr=98 args=\[\w+, 8a, 1, 0, 0, 2\]',
            lambda m:m[0][:-2]+b'1]')


    c.regex('adopt-parent','getppid',kernel,
            rb'OS156_RET pid=\d+ thread=\d+ nr=173 result=Ok\('+c.child('adopt')+rb'\)',
            lambda m:m[0].replace(b'Ok(',b'Ok(1'))
    c.output('wait-status','WNOHANG, direct reap or duplicate wait','wait',
             lambda data:data.replace(b' 1792 ',b' 1793 '))

    c.regex('foreign-peer','peer credentials',kernel,
            rb'OS156_PEER pid='+c.child('uds')+rb' fd=\d+ peer=\d+ uid=0 gid=0 len=12',
            lambda m:m[0].replace(b'uid=0',b'uid=1'))
    c.regex('ancillary-byte','ancillary delivery',kernel,
            rb'OS156_SCM pid='+c.child('rights')+rb' op=send .*? byte=65 cloexec=0',
            lambda m:m[0].replace(b'byte=65',b'byte=66'))
    c.regex('foreign-view','shared offsets or private isolation',kernel,
            rb'OS156_VIEW pid='+c.child('map')+rb' fd=\d+ inode=\d+ object=\d+ vmo=\d+ shared=false',
            lambda m:m[0].replace(b'shared=false',b'shared=true'))
    c.regex('early-takeover','lock timeline',kernel,
            rb'OS156_LOCK pid='+c.child('joint')+rb' fd=\d+ inode=\d+ object=\d+ op=6 result=Err\(EAGAIN\)',
            lambda m:m[0].replace(b'Err(EAGAIN)',b'Ok(())'))


def verify(manifest, root, out, foreign=None):
    start = time.monotonic()
    scope()
    require(root.is_relative_to(P) and root.resolve(strict=True) == root and
            not out.is_relative_to(root), 'evidence scope')
    if foreign is not None:
        require(foreign != root and foreign.is_relative_to(P) and
                foreign.resolve(strict=True) == foreign and not out.is_relative_to(foreign),
                'foreign evidence scope')
    replay = Replay(manifest, root, fresh(out))
    with patch.object(legacy, 'sha', replay.checked_sha):
        replay.positive()
        process_controls(replay)
        log_controls(replay)
        event_controls(replay)
        repair_controls.verify(replay, foreign)
        stack_check.controls(replay)
        verify156.suite(replay.m, replay.digest, replay.copy, 'full')
    require(sha(manifest) == replay.digest, 'manifest changed')
    for path,(ident,_) in replay.cache.items():
        require(identity(path) == ident, 'input disk changed')
    require(all(sha(path) == replay.index[str(path.relative_to(root))]
                for path in replay.files), 'evidence changed')
    write(out/'results.json', dict(manifest=replay.digest, accepted=replay.seal,
                                   controls=replay.results, seconds=time.monotonic()-start))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--foreign', type=Path,
                        help='another full batch to splice from (default: this batch, cold2)')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    verify(args.manifest, args.run, args.out, args.foreign)
