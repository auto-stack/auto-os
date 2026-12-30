"""Strict transcript validation for the PLAN-156 GNU PIE (V-02..V-07).

The outer checker separately validates the frozen ELF files, raw kernel trace
and, on Aunix, the supervisor's capture of the paused child's process maps.
"""
import hashlib
from pathlib import Path
import re
import struct

ROOT = "/run/os153/"
GNU = "/nix/store/y8g2m8zha8fdwd6klf3jngqndf9nv9j2-glibc-2.42-100/lib/"
LIB = "lib/libos156probe.so.1"
OBJECTS = (ROOT + "bin/probe", ROOT + LIB, GNU + "libc.so.6", GNU + "ld-linux-aarch64.so.1")


def require(condition, error):
    if not condition:
        raise ValueError(error)


def numbers(fields):
    require(all(re.fullmatch(r"0|-?[1-9][0-9]{0,19}", v) for v in fields), "integer format")
    return tuple(map(int, fields))


class Transcript:
    def __init__(self, stdout):
        require(stdout.endswith("\n") and stdout.isascii(), "partial transcript")
        self.rows = stdout[:-1].split("\n")

    def row(self, tag, size):
        require(self.rows, f"missing {tag}")
        key, *fields = self.rows.pop(0).split(" ")
        require(key == tag and len(fields) == size and all(fields), f"expected {tag}")
        return fields

    def ints(self, tag, size):
        return numbers(self.row(tag, size))


def _load(t, linux, token):
    names = OBJECTS + (("linux-vdso.so.1",) if linux else ())
    images = {}
    for name in names:
        actual, *fields = t.row("object", 10)
        require(actual == name, "unexpected loaded object")
        base, phdr, count, offset, lo, hi, pc, left, right = numbers(fields)
        require(0 < base < 2**56 and base % 4096 == 0 and phdr == base + 64
                and 0 < count < 65536 and 0 <= offset < 2**32, "ELF headers")
        require(base <= lo <= pc < hi < base + 2**32, "function outside executable LOAD")
        if name in (OBJECTS[0], OBJECTS[3]):
            require(pc == base + offset and offset, "wrong ELF entry")
        if linux:
            require(left > 0 and left % 4096 == right % 4096 == 0
                    and left <= lo <= pc < hi <= right, "executable maps range")
        else:
            require(left == right == 0, "unexpected procfs maps")
        images[name] = (base, phdr, count, offset, lo, hi, pc, left, right)
    ranges = sorted((im[0], im[5]) for im in images.values())
    require(all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:])), "overlapping ELF images")
    sp, path, *fields = t.row("aux", 14)
    sp, = numbers([sp])
    base, entry, phdr, ent, count, page, random, read, hwcap, hwcap2, vdso, pairs = numbers(fields)
    app = images[OBJECTS[0]]
    require(path == OBJECTS[0] and base == images[OBJECTS[3]][0], "interpreter base or execfn")
    require(entry == app[6] and (phdr, count) == app[1:3] and ent == 56, "PIE auxv")
    require(page == 4096 and 0 < sp < 2**56 and sp % 16 == 0
            and sp < random < sp + 65536 and read == 16 and 12 <= pairs < 64, "initial stack")
    require(vdso == (images[names[-1]][0] if linux else 0), "vDSO identity")
    require(0 <= hwcap < 2**64 and 0 <= hwcap2 < 2**64, "CPU feature words")
    env, *fields = t.row("data", 10)
    result = 156
    for byte in token.encode("ascii"):
        result = (33 * result + byte) & 0xffffffff
    require(env == token and numbers(fields) == (0, 0, 0, 0, 19, 0, 1, 0, result),
            "environment, identities, constructor, BSS or DSO computation")
    return {"images": images, "sp": sp, "hwcap": (hwcap, hwcap2), "random": random,
            "aux": (base, entry, phdr, ent, count, page)}


def _function(data, symbol):
    """Read the defining DSO's dynamic symbol, never a PLT stub in the PIE."""
    shoff, = struct.unpack_from("<Q", data, 40)
    stride, count = struct.unpack_from("<HH", data, 58)
    require(stride == 64 and shoff + stride * count <= len(data), "section table")
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * stride)
                for i in range(count)]
    matches = []
    for _, kind, _, _, off, size, link, _, _, step in sections:
        if kind != 11:  # SHT_DYNSYM
            continue
        require(step == 24 and size % step == 0 and off + size <= len(data)
                and link < count and sections[link][1] == 3, "dynamic symbol table")
        start, length = sections[link][4:6]
        require(start + length <= len(data), "dynamic strings")
        strings = data[start:start + length]
        for pos in range(off, off + size, step):
            key, info, _, section, value, _ = struct.unpack_from("<IBBHQQ", data, pos)
            if section and info & 15 == 2 and strings.startswith(symbol + b"\0", key):
                matches.append(value)
    require(len(matches) == 1 and matches[0] > 0, f"missing or ambiguous {symbol!r}")
    return matches[0]


def _check_pages(maps, name, base, segment):
    """RELRO may split the file mapping. Beyond the final partial page the
    zero-filled tail belongs to an anonymous mapping, not the next file.
    """
    _, flags, offset, va, _, size, memory, _ = segment
    start = (base + va) & -4096
    file_end = (base + va + size + 4095) & -4096
    end = (base + va + memory + 4095) & -4096
    cursor = start
    for lo, hi, perms, file_at, path in maps:
        if hi <= cursor or lo >= end:
            continue
        require(lo <= cursor and perms[0] == "r" and perms[3] == "p"
                and ("x" in perms) == bool(flags & 1) and ("w" not in perms or flags & 2),
                f"{name} incomplete or inconsistent LOAD permissions")
        if cursor < file_end:
            require(path == name and hi <= file_end and
                    file_at + cursor - lo == (offset & -4096) + cursor - start,
                    f"{name} file-backed LOAD offset")
        else:
            require(not path or path.startswith("[anon:"), f"{name} anonymous BSS")
        cursor = min(hi, end)
    require(cursor == end, f"{name} truncated LOAD")


def verify_images(m, record, result, mode):
    """Join the live V-02 report to the four frozen ELF files.

    supervision.mappings already checks map syntax, order, source identity
    and the child's executable ranges against the supervisor's snapshot.
    """
    stage = m["stage"]
    root = Path(stage["root"])
    require(mode in ("aunix", "tcg", "kvm") and record["case"] == "load"
            and record["path"] == OBJECTS[0] and record["sha256"] == stage["guest"][OBJECTS[0]],
            "load record identity")
    linux = mode == "aunix"
    require(bool(record["maps"]) == linux, "live maps platform")
    maps = []
    for row in record["maps"].splitlines():
        region, perms, offset, _, _, *path = row.split(maxsplit=5)
        lo, hi = (int(x, 16) for x in region.split("-"))
        maps.append((lo, hi, perms, int(offset, 16), path[0] if path else ""))
    sp, random = result["sp"], result["random"]
    if linux:
        require(any(lo <= sp < random and random + 16 <= hi and perms == "rw-p"
                    and path == "[stack]" for lo, hi, perms, _, path in maps),
                "SP or AT_RANDOM outside initial stack")
    images = result["images"]
    extents = []
    for name in OBJECTS:
        relative = name[1:]
        source = root / relative
        require(source.resolve(strict=True) == source and source.is_file(), "ELF source path")
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        require(digest == stage["guest"][name] == stage["files"][relative], "ELF source digest")
        if name.startswith(ROOT):
            require(digest == stage["vdb"][name[len(ROOT):]], "Aunix PIE or DSO digest")
        require(len(data) >= 64 and data[:7] == b"\x7fELF\x02\x01\x01"
                and struct.unpack_from("<HHI", data, 16) == (3, 183, 1), "AArch64 ET_DYN")
        entry, phoff = struct.unpack_from("<QQ", data, 24)
        ehsize, stride, count = struct.unpack_from("<HHH", data, 52)
        base, phdr, reported, entry_off, left, right, pc, _, _ = images[name]
        require((ehsize, stride, count, entry, base + phoff) == (64, 56, reported, entry_off, phdr)
                and phoff + count * stride <= len(data), f"{name} program header identity")
        headers = [struct.unpack_from("<IIQQQQQQ", data, phoff + i * stride) for i in range(count)]
        loads = [seg for seg in headers if seg[0] == 1]
        require(loads and loads[0][2:4] == (0, 0) and loads[0][5] >= phoff + count * stride,
                "program headers outside first LOAD")
        if name == OBJECTS[0]:
            interp = [data[h[2]:h[2] + h[5]] for h in headers if h[0] == 3]
            require(interp == [OBJECTS[3].encode() + b"\0"], "PT_INTERP identity")
            require(result["aux"] == (images[OBJECTS[3]][0], base + entry, base + phoff,
                                      stride, count, 4096), "auxv does not describe actual PIE")
        symbol = {OBJECTS[1]: b"probe_fold", OBJECTS[2]: b"getpid"}.get(name)
        require(pc == base + (_function(data, symbol) if symbol else entry),
                f"{name} function/entry offset")
        for seg in loads:
            _, flags, offset, va, _, size, memory, align = seg
            require(0 < size <= memory and offset + size <= len(data) and
                    align == 65536 and va % align == offset % align, f"{name} LOAD bounds/alignment")
            # Linux maps its interpreter via a separate page-granular mmap.
            # Other ELF biases must also respect the linker's larger alignment.
            bias_align = 4096 if linux and name == OBJECTS[3] else align
            require(base % bias_align == 0, f"{name} load bias alignment")
            if flags & 1:
                require((left, right) == (base + va, base + va + memory)
                        and left <= pc < left + size, f"{name} executable LOAD offsets")
            if linux:
                _check_pages(maps, name, base, seg)
            extents.append(((base + va) & -4096, (base + va + memory + 4095) & -4096))
    extents.sort()
    require(all(a[1] <= b[0] for a, b in zip(extents, extents[1:])), "overlapping PT_LOAD pages")
    require(all(hi <= sp or random + 16 <= lo for lo, hi in extents), "ELF overlaps stack")


def _tls(t, pid, bad):
    root = ROOT + ("bad/" if bad else "")
    require(t.row("source", 3) == [root + "bin/probe", root + LIB, "1"], "TLS library")
    ids, tp, addresses, output = [], set(), [], []
    for i in range(3):
        index, owner, tid = t.ints("thread", 3)
        require(index == i and owner == pid and tid > 0 and tid not in ids, "TLS identity")
        require((i == 0) == (tid == pid), "TLS leader")
        ids.append(tid)
        before = t.ints("before", 9)
        written = t.ints("written", 9)
        after = t.ints("after", 9)
        require(before[:5] == written[:5] == after[:5] and before[0] not in tp,
                "TLS addresses changed or shared thread pointer")
        require(all(0 < a < 2**56 and a % 4 == 0 for a in before[:5])
                and len(set(before[1:5])) == 4, "invalid TLS addresses")
        tp.add(before[0])
        addresses.extend(before[1:5])
        expected = (100 + i, 200 + i, 300 + i, 400 + i)
        require(before[5:] == (17, 0, 31, 0) and written[5:] == expected, "TLS initialization/write")
        require(after[5:7] == expected[:2], "PIE TLS corruption")
        output.append(after[7:])
    # Apply the same isolation predicate to the control and to the bad DSO.
    isolated = output == [(300, 400), (301, 401), (302, 402)] and len(set(addresses)) == 12
    if bad:
        require(not isolated and output == [(302, 402)] * 3
                and len(set(addresses)) == 8 and addresses[2:4] == addresses[6:8] == addresses[10:12],
                "missing shared-DSO TLS contamination")
    else:
        require(isolated, "shared-DSO TLS contamination")
    return {"tids": ids, "isolated": isolated}


def _asleep(observed, expected_tid, value, op, address=None):
    tid, nr, addr, flags, val, mask = observed
    require(tid == expected_tid and nr == 98 and addr > 0 and addr % 4 == 0 and val == value,
            "Aunix futex waiter")
    if address is None:
        require(flags in (9, 265) and mask == 0xffffffff, "join must await shared child tid")
    else:
        require(addr == address and flags == op | 128 and mask == 1, "wrong private futex/mask")


def _threads(t, pid, linux):
    rc, err, leader, p1, a, p2, b, busy = t.ints("workers", 8)
    require((rc, err, busy) == (-1, 22, 16) and leader == p1 == p2 == pid, "clone or tryjoin")
    require(a > 0 and b > 0 and len({pid, a, b}) == 3, "thread identities")
    if linux:
        _asleep(t.ints("asleep", 6), pid, a, 9)
    require(t.ints("joined", 3) == (1001, b, 1002), "join values or survivor")
    return {"tids": [pid, a, b]}


def _futex(t, pid, linux):
    tids = []
    location = None
    for op in (0, 9):
        if linux:
            observed = t.ints("asleep", 6)
        if op:
            require(t.ints("mismatch", 2) == (2, 0), "nonintersecting mask woke waiter")
        command, tid, addr, word, woke, result, empty = t.ints("wake", 7)
        if linux:
            _asleep(observed, tid, 29, op, addr)
        require(command == op and tid > 0 and tid != pid and tid not in tids, "wrong futex thread")
        require(addr > 0 and addr % 4 == 0 and location in (None, addr), "futex address")
        require((word, woke, result, empty) == (29, 1, 0, 0), "futex wake count or wait return")
        tids.append(tid)
        location = addr
    require(t.ints("errors", 3) == (-11, -22, -22), "futex value/zero mask errors")
    for op in (0, 9):
        command, start, arg, deadline, end, result, empty = t.ints("timeout", 7)
        require(command == op and start >= 0 and deadline == start + 5000000
                and arg == (deadline if op else 5000000), "relative or absolute futex deadline")
        require(end >= deadline and (result, empty) == (-110, 0), "early timeout or stale waiter")
    return {"tids": tids, "address": location}


def _wait(t, pid):
    direct, pending, any_child, got, status, twice, none = t.ints("wait", 7)
    require((pending, any_child, got, status, twice, none) == (0, 0, direct, 1792, -10, -10),
            "WNOHANG, direct reap or duplicate wait")
    fault, got, raw, sig, core = t.ints("udf", 5)
    require(got == fault and sig == 4 and core in (0, 1) and raw == 4 + 128 * core, "UDF status")
    first, second, got_b, sb, got_a, sa, none = t.ints("reverse", 7)
    require((got_b, sb, got_a, sa, none) == (second, 1280, first, 768, -10), "directed wait")
    children = (direct, fault, first, second)
    require(min(children) > 0 and pid not in children and len(set(children)) == 4, "child identities")
    return {"children": children, "fault_status": raw}


def _adopt(t, pid):
    before, enabled, middle, leaf, old, early, m, sm, new_leaf, parent, got, sl, none = t.ints("adopt", 13)
    require((before, enabled, early) == (0, 1, -10), "subreaper state or early wait")
    require(min(middle, leaf) > 0 and len({pid, middle, leaf}) == 3, "three generations")
    require(old == m == middle and sm == 0 and leaf == new_leaf == got and parent == pid
            and sl == 2304 and none == -10, "orphan parent or reap")
    return {"children": (middle, leaf)}


def verify(case, token, pid, stdout: str, mode):
    """Validate all lines and return identifiers for independent trace checks."""
    require(mode in ("aunix", "tcg", "kvm") and pid > 0 and re.fullmatch("[0-9a-f]{32}", token),
            "case metadata")
    linux = mode == "aunix"
    t = Transcript(stdout)
    require(t.row("case", 4) == [case, token, str(pid), "linux" if linux else "zcore"], "case identity")
    if case == "load":
        details = _load(t, linux, token)
    elif case in ("tls", "badtls"):
        details = _tls(t, pid, case == "badtls")
    elif case == "threads":
        details = _threads(t, pid, linux)
    elif case == "futex":
        details = _futex(t, pid, linux)
    elif case == "wait":
        details = _wait(t, pid)
    elif case == "adopt":
        details = _adopt(t, pid)
    else:
        raise ValueError(f"unexpected ELF case {case}")
    require(not t.rows, "extra transcript rows")
    return details
