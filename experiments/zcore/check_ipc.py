#!/usr/bin/env python3
"""PLAN-127 V-03. Check a completed ipc-dyn boot and optional separate rights boot."""
import argparse
from collections import Counter
from pathlib import Path
import re
import sys

from check_native import RBOOT, check_boot, once, ordered, require


def check_pair(log, cmd, program):
    for token in ("OS127_RUN=", "Run Linux process:", "sys_bind:", "sys_listen:",
                  "sys_connect:", "wait4:", "exited with code"):
        once(log, token)
    forks = re.findall(r"linux_syscall::task\] fork: ([1-9]\d*) -> ([1-9]\d*)$", log, re.M)
    require(len(forks) == 1 and forks[0][0] != forks[0][1], "kernel fork identities")
    parent, child = forks[0]
    fork = f"fork: {parent} -> {child}\n"
    wait = f"wait4: target=Pid({child}),"
    args = '", "'.join(program.split("?"))
    ordered(log, "zcore] Boot options:", f'cmdline: "{cmd}",', f'root_proc: "{program}",',
            "zcore::fs] Opening the rootfs...", f'Run Linux process: args=["{args}"],',
            "zcore::utils] executor run!", "sys_bind: sockfd:3,", "sys_listen: fd:3, backlog:1\n",
            fork, "sys_connect: sockfd:3,", wait,
            f'zcore::utils] process "root"({parent}) exited with code 0\n', "shutdown...")
    require(log.rstrip().endswith("shutdown...") and "execve:" not in log, "unexpected guest")
    # The wait can start on either side of child exit. Its result must be
    # returned after child termination and before the parent's successful exit.
    require(log.count("exit_group:") == log.count("exit_group: code=0\n") == 2, "exit codes")
    first, last = log.index("exit_group:"), log.rindex("exit_group:")
    require(log.index(fork) < first < last < log.index("exited with code") and
            f"<= Ok({child})\n" in log[max(first, log.index(wait)):last], "wait4 result")
    before, after = log.split(fork)
    socket = "sys_socket: domain:1, type:1, protocol:0\n"
    require(log.count("sys_socket:") == 2 and once(before, socket) < before.index("sys_bind:") and
            once(after, socket) < after.index("sys_connect:"), "AF_UNIX stream sockets")
    peers = re.findall(r"sys_getsockopt: sockfd:(\d+), level:1, optname:17,", after)
    require(log.count("sys_getsockopt:") == 2 and sorted(peers) == ["3", "4"] and
            after.index("sys_connect:") < after.index("sys_getsockopt:"), "SO_PEERCRED")
    require(before.count("<= Ok(1000)\n") >= 2, "non-root credentials")
    return parent, child, after


def check_ipc(lines, log, parent, child):
    def peer(pid, other):
        return (f"OS125_IPC pid={pid} uid=1000 peer_pid={other} "
                f"peer_uid=1000 expected_pid={other}")

    require(lines[:1] == [f"OS125_IPC server_pid={parent} uid=1000"] and
            set(lines[1:3]) == {peer(parent, child), peer(child, parent)}, "IPC PID or UID")
    require(lines[3:] == ["OS125_IPC flock=contended", "OS125_IPC uds=bidirectional mmap=shared",
                          "OS125_IPC flock=reacquired", "OS125_IPC_PASS"], "IPC lock, mapping or EOF")
    # flock has no named INFO trace. Its sole EAGAIN must occur after the
    # client's independent open, between the server and client frame mappings.
    create = "flags=RDWR | CREATE | EXCLUSIVE, mode=0o600\n"
    reopen = "flags=RDWR, mode=0o0\n"
    mmap = ("mmap: addr=0x0, size=0x1000, prot=READ | WRITE, flags=SHARED, "
            "fd=FileDesc(5), offset=0x0\n")
    require(log.count("flags=SHARED") == log.count(mmap) == 2, "two file-backed mappings")
    first, middle, last = log.split(mmap)
    for text in (middle, last):
        end = once(text, "close: fd=FileDesc(5)\n")
        addresses = re.findall(r"linux_syscall\] <= Ok\(([1-9]\d*)\)\n", text[:end])
        require(any(int(addr) % 4096 == 0 for addr in addresses), "shared mapping result")
    ordered(first, 'path="claim", ' + create, 'path="frame", ' + create,
            "ftruncate: fd=FileDesc(5), len=4096\n")
    once(log, "<= Err(EAGAIN)")
    ordered(middle, 'path="claim", ' + reopen, "<= Err(EAGAIN)", 'path="frame", ' + reopen)
    ordered(last, 'path="rq.sock", flags=', 'path="frame", flags=', 'path="claim", flags=')
    transfers = re.findall(r"\] (read|write): fd=FileDesc\((\d+)\), base=0x[0-9a-f]+, len=0x1\n", log)
    require([fd for op, fd in transfers if op == "write" and fd != "1"] == ["4", "3", "4"] and
            sorted(fd for op, fd in transfers if op == "read") == ["3", "3", "4"],
            "bidirectional socket transfers")


def check_rights(lines, log, parent, child):
    # Each field is one write. Parent and child reports interleave freely.
    expected = f"""rights.begin={parent} uid.before=0 uid.setuid=0 uid.real=1000 uid.effective=1000
        dir.mkdir=0 dir.chdir=0 rights.socket=3 rights.bind=0 rights.listen=0
        rights.child={child} rights.connect=0 rights.accept=4
        peer.getsockopt=0 peer.expected_pid={parent} peer.pid={parent} peer.uid=1000 peer.gid=0 peer.len=12
        peer.getsockopt=0 peer.expected_pid={child} peer.pid={child} peer.uid=1000 peer.gid=0 peer.len=12
        rights.recvmsg=1 rights.sendmsg=1 rights.received_fd=4 rights.file_byte=88 rights.reply=66
        wait.pid={child} wait.raw=0 rights.size=2 rights.changed_byte=89 dir.rmdir=0 rights.pass=1 cases=1"""
    require(Counter(lines) == Counter("OS127_PROBE " + s for s in expected.split()),
            "rights credentials, fd, bytes, wait or completion")
    ordered("\n".join(lines), "rights.begin=", "rights.listen=", "rights.connect=", "rights.recvmsg=",
            "rights.received_fd=", "rights.file_byte=", "rights.reply=", "wait.pid=", "wait.raw=",
            "rights.size=", "rights.changed_byte=", "dir.rmdir=", "rights.pass=", "cases=")
    # The client receives fd 4, also the server's socket number in its own
    # table. Check both reads, the write to the received file and the reply.
    # The server can start waiting for the reply *before* the child
    # enters recvmsg. Require a one-byte read between recvmsg and the
    # write through the newly received descriptor in either schedule.
    receive = once(log, "sys_recvmsg: sockfd:3,")
    write = once(log, "write: fd=FileDesc(4),")
    reads = list(re.finditer(r"read: fd=FileDesc\(4\), base=0x[0-9a-f]+, len=0x1\n", log))
    require(len(reads) == 2 and any(receive < r.start() < write for r in reads), "recvmsg timing")
    ordered(log, 'path="shared", flags=RDWR | CREATE | EXCLUSIVE, mode=0o600',
            "write: fd=FileDesc(5),", "lseek: fd=FileDesc(5), pos=Start(0)",
            'path="shared", flags=RDONLY,', "write: fd=FileDesc(4),", "write: fd=FileDesc(3),",
            f"wait4: target=Pid({child}),", "read: fd=FileDesc(6),")
    require(log.count("read: fd=FileDesc(4),") == 2 and
            log.index('path="shared", flags=(empty)') < log.index("read: fd=FileDesc(4),") <
            log.index("write: fd=FileDesc(4),") and
            re.search(r"read: fd=FileDesc\(6\), base=0x[0-9a-f]+, len=0x2\n"
                      r"\[[^\n]* linux_syscall\] <= Ok\(2\)\n", log),
            "rights unlink, client file access or server readback")


def check(root, kernel_sha, image_sha, efi_sha, rights=False):
    program = "/bin/probe?rights" if rights else "/bin/ipc-dyn"
    require(re.fullmatch(r"[a-zA-Z0-9._-]+", root.name), "invalid run ID")
    cmd = f"LOG=info:OS127_RUN={root.name}:ROOTPROC={program}"
    serial = (root / "serial.log").read_text(encoding="utf-8")
    kernel = (root / "kernel.log").read_text(encoding="utf-8")
    require(not re.search(r"panic|ERROR|unsupported trap|unknown syscall|failed to handle|"
                          r"Starry\s*OS|LibOS|OS125_IPC_FAIL", serial + kernel, re.I),
            "mixed evidence or kernel failure")
    once(serial, "OS127_RUN=")
    ordered(serial, "BdsDxe: starting Boot", "bootloader is running",
            r"opening file: \EFI\Boot\rboot.conf", f'cmdline: "{cmd}",',
            r"opening file: \EFI\zCore\zcore.elf", r"opening file: \EFI\zCore\x86_64.img",
            "mapping ELF", "exit boot services")
    header, output = serial.split("exit boot services\n", 1)
    require("OS125_" not in header and "OS127_PROBE" not in header and output.endswith("\n"),
            "guest output boundaries")
    parent, child, after = check_pair(kernel, cmd, program)
    (check_rights if rights else check_ipc)(output.splitlines(), after, parent, child)
    lengths = re.findall(r"write: fd=FileDesc\(1\), base=0x[0-9a-f]+, len=(0x[0-9a-f]+)\n", kernel)
    require(sum(int(n, 16) for n in lengths) == len(output.encode()), "stdout byte count")
    esp = check_boot(root, cmd, kernel_sha, image_sha, efi_sha, input_device="ps2")
    return f"run={root.name} parent={parent} child={child} uid=1000 esp={esp}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--kernel-sha256", required=True)
    parser.add_argument("--image-sha256", required=True)
    parser.add_argument("--efi-sha256", default=RBOOT)
    parser.add_argument("--rights-dir", type=Path)
    parser.add_argument("--rights-image-sha256")
    args = parser.parse_args()
    try:
        require(bool(args.rights_dir) == bool(args.rights_image_sha256), "supply both rights options")
        ipc = check(args.run_dir.absolute(), args.kernel_sha256, args.image_sha256, args.efi_sha256)
        if args.rights_dir:
            require(args.rights_dir.name != args.run_dir.name, "rights requires a distinct run")
            rights = check(args.rights_dir.absolute(), args.kernel_sha256,
                           args.rights_image_sha256, args.efi_sha256, rights=True)
            print(f"OS127_RIGHTS_PASS {rights} received_fd=4 file=XY")
        print(f"OS127_IPC_PASS {ipc} scm_rights={'verified' if args.rights_dir else 'not-tested'}")
    except (OSError, ValueError, IndexError) as exc:
        print(f"OS127_IPC_FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
