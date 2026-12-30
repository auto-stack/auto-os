"""Check PLAN-156 F-02/F-03 against actual actors in a verified batch."""
import hashlib
import json
import re

from profile156 import PREFIX, SO, legacy, plain, require, transform, write
from verify156 import validate_batch


def unique(pattern, data):
    matches = re.findall(pattern, data, re.M)
    require(len(matches) == 1, 'ambiguous witness: ' + pattern.decode())
    return matches[0]


def segment(serial, kernel, nonce):
    """Return the entire successful nointerp subtree and its actor identities."""
    parent = unique(rb'^OS156_START nonce=' + nonce + rb' case=full .* pid=(\d+)$', serial)
    child = unique(rb'^OS156_RESULT case=nointerp child=(\d+) waited=\1 status=0 ', serial)
    first = unique(rb'^[^\n]*\] fork: ' + parent + rb' -> ' + child + rb'\n', kernel)
    last = unique(rb'^[^\n]*\] OS153_WAIT parent=' + parent + rb' pid=' + child +
                  rb' status=0\n', kernel)
    start = kernel.index(first)
    block = kernel[start:kernel.index(last, start) + len(last)]
    tid = unique(rb'OS156_CALL pid=' + child + rb' thread=(\d+) nr=221 ', block)
    require(block.count(b'OS156=' + nonce) == 1 and
            b'path=/run/os153/bin/nointerp errno=ENOENT' in block, 'nointerp exec witness')
    return block, (parent, child, tid)


def splice(c, foreign):
    # A prior release need not have the same guest binaries. Only consume its
    # immutable, internally consistent UART pair as a source of negative data.
    source = foreign if foreign is not None else c.root
    slot = source / 'cold2'
    meta = json.loads(plain(source / 'suite.json').read_bytes())
    batch = meta['batch']
    validate_batch(batch)
    process = json.loads(plain(slot / 'process.json').read_bytes())
    token = batch['tokens']['cold2']
    require(meta['suite'] == 'full' and process['manifest'] == meta['manifest'] and
            process['batch_id'] == batch['id'] and process['token'] == token and
            (process['label'], process['mode'], process['case']) == ('cold2', 'kvm', 'full') and
            (batch['id'] != c.batch['id'] if foreign is not None else batch == c.batch) and
            token != c.batch['tokens']['cold1'], 'splice source identity')
    legacy.qmp(process)
    logs = {name: plain(slot / name).read_bytes()
            for name in ('serial.log', 'kernel.log', 'serial.raw')}
    require(all(hashlib.sha256(value).hexdigest() == process['logs'][name]
                for name, value in logs.items()) and
            legacy.split_uart(logs['serial.raw']) == (logs['serial.log'], logs['kernel.log']),
            'splice source capture')
    donor, actors = segment(logs['serial.log'], logs['kernel.log'], token.encode())
    target = c.root / 'cold1'
    old, expected = segment(c.files[target / 'serial.log'], c.files[target / 'kernel.log'],
                            c.batch['tokens']['cold1'].encode())
    # Leave every byte untouched for matching roles. If an earlier kernel
    # assigned different IDs, normalize only the actor fields, never the nonce.
    ids = dict(zip(actors, expected))
    require(len(ids) == len(set(expected)) == 3, 'distinct nointerp actors')
    donor = re.sub(rb'(pid=|parent=|thread=|fork: | -> |target=Pid\(|<= Ok\()(\d+)\b',
                   lambda m: m[1] + ids.get(m[2], m[2]), donor)
    require(b'OS156=' + token.encode() in donor, 'lost foreign challenge')
    write(c.out / 'splice-source.json',
          dict(source=transform(str(slot), True), batch=batch['id'], token=token,
               manifest=meta['manifest'], kernel=process['logs']['kernel.log'],
               actors={a.decode(): b.decode() for a, b in ids.items()}, target='cold1'))
    c.replace('splice', 'exec challenge', 'kernel.log', old, donor, whole=True)


def verify(c, foreign):
    kernel = 'kernel.log'
    log = c.files[c.root / 'cold1' / kernel]

    def ret(key, reason, pid, nr, old, new):
        prefix = rb'OS156_RET pid=' + pid + rb' thread=\d+ nr=' + str(nr).encode() + rb' result='
        c.regex(key, reason, kernel, prefix + old + rb'$', lambda m: m[0].split(b'result=')[0] +
                b'result=' + new)

    ret('write', 'static write syscall', c.child('hello'), 64, rb'Ok\(14\)', b'Ok(0)')
    ret('exec-fd', 'failed exec descriptor', c.child('nointerp'), 67, rb'Ok\(33\)', b'Err(EBADF)')
    ret('known-negative', 'exec syscall', c.child('hello'), 221, rb'Ok\(0\)', b'Err(ENOENT)')

    pid = c.child('load')
    lib = re.escape((PREFIX + 'lib/' + SO).encode())
    addr = unique(rb'OS156_MAP pid=' + pid + rb' path=' + lib +
                  rb' addr=0x([a-f0-9]+) len=0x\w+ offset=0x0 prot=5$', log)
    c.regex('map-fd', 'file mmap syscall', kernel,
            rb'(OS156_CALL pid=' + pid + rb' thread=\d+ nr=222 args=\[' + addr +
            rb', \w+, 5, \w+, )\w+, 0\]', lambda m: m[1] + b'ffffffffffffffff, 0]')

    pid = c.child('threads')
    first, second = re.findall(rb'OS156_CLONE pid=' + pid + rb' tid=(\d+) ', log)
    prefix = b'OS156_RET pid=' + pid + b' thread=' + first + b' nr=178 result=Ok('
    c.replace('tid', 'gettid actor', kernel, prefix + first + b')', prefix + second + b')')
    pid = c.child('futex')
    tid, addr = unique(rb'OS156_FUTEX pid=' + pid +
                       rb' thread=(\d+) addr=(0x\w+) mask=1 reason=timeout ', log)
    c.regex('queue', 'timeout queue', kernel,
            rb'^[^\n]*\] OS156_QUEUE pid=' + pid + rb' thread=' + tid + rb' addr=' + addr +
            rb' mask=1 value=29\n', lambda m: b'')
    c.regex('prctl', 'subreaper calls', kernel,
            rb'OS156_CALL pid=' + c.child('adopt') + rb' thread=\d+ nr=167 args=\[24, 1,',
            lambda m: m[0][:-2] + b'0,')

    ret('offset', 'sender shared offset', c.child('rights'), 62, rb'Ok\(2\)', b'Ok(0)')
    viewer = unique(rb'\] fork: ' + c.child('map') + rb' -> (\d+)$', log)
    c.regex('page', 'view mapping', kernel,
            rb'OS156_MAP pid=' + viewer + rb' path=frame addr=0x\w+ len=0x1000 offset=0x1000 prot=3',
            lambda m: m[0].replace(b'offset=0x1000', b'offset=0x0'))
    ret('dup', 'lock duplicate', c.child('lock'), 23, rb'Ok\(\d+\)', b'Err(EBADF)')
    _, client = re.findall(rb'\] fork: ' + c.child('joint') + rb' -> (\d+)$', log, re.M)
    ret('eof', 'joint stream', client, 63, rb'Ok\(0\)', b'Ok(1)')
    c.process('one-ns', 'monotonic interval', lambda r: r.update(stop=r['start'] + 1))
    c.regex('service', 'Aunix service', 'serial.log', rb'Stopped [^\n]*os153-native\.service',
            lambda m: m[0].replace(b'Stopped', b'Failed!'), 'linux')
    c.replace('static-token', 'exec challenge', kernel,
              b'OS156=' + c.batch['tokens']['stderr'].encode(),
              b'OS156=' + c.batch['tokens']['cold2'].encode(), 'stderr')
    splice(c, foreign)
    exit_controls(c, log)


def exit_controls(c, log):
    """Change one VMO observation without disturbing the peer's bytes."""
    parent = c.child('lifetime')
    normal, fatal = re.findall(rb'\] fork: ' + parent + rb' -> (\d+)$', log, re.M)
    for child, key in ((normal, 'normal'), (fatal, 'fatal')):
        inode, vmo = unique(rb'OS156_VIEW pid=' + child +
                            rb' fd=\d+ inode=(\d+) object=\d+ vmo=(\d+) shared=true ', log)
        obj = b' inode=' + inode + b' vmo=' + vmo + b' live='
        peer = b'OS156_REFS waited=' + child + obj
        owner = b'OS156_REFS waited=' + parent + obj
        for suffix, witness, before, after in (('leak', peer, b'1', b'2'),
                                                ('early', peer, b'1', b'0'),
                                                ('last', owner, b'0', b'1')):
            c.replace('exit-' + key + '-' + suffix, 'post-wait references', 'kernel.log',
                      witness + before, witness + after)
