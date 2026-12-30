/* PLAN-156. Direct AArch64 calls as in ../../native/supervise.c.
 * No loader or libc in the observer. Only file digests and absolute
 * fixture names are supplied by the preparation stage. */
#include <asm/signal.h>
#include <asm/unistd.h>
#include <linux/fcntl.h>
#include <asm/errno.h>
#include "generated.h"

/* Keep the original argc/argv even on an upstream 8-byte aligned stack. */
__asm__(".text\n.global _start\n_start:\n"
        "mov x2, sp\nldr x0, [x2]\nadd x1, x2, #8\n"
        "and x2, x2, #-16\nmov sp, x2\nb supervise\n");

static long syscall5(long nr, long a, long b, long c, long d, long e) {
    register long x8 __asm__("x8") = nr;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    __asm__ volatile("svc #0" : "+r"(x0) :
                     "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory", "cc");
    return x0;
}

#define call(name,a,b,c,d) syscall5(__NR_##name,(long)(a),(long)(b),(long)(c),(long)(d),0)

static _Noreturn void finish(int code) {
    call(exit_group, code, 0, 0, 0);
    __builtin_trap();
}

/* One write per record so kernel diagnostics cannot fall between fields. */
static long report_fd = 1;
static char message[1024];
static unsigned used;
static const char digits[] = "0123456789abcdef";

static void put(char ch) {
    if (used >= sizeof message) finish(125);
    message[used++] = ch;
}

static void text(const char *s) {
    while (*s) put(*s++);
}

static void number(long value) {
    unsigned long n = value;
    if (value < 0) {
        n = -n;
        put('-');
    }
    char buf[24];
    unsigned i = 0;
    do {
        buf[i++] = '0' + n%10;
        n /= 10;
    } while (n);
    while (i) put(buf[--i]);
}

static void emit(void) {
    put('\n');
    if (call(write, report_fd, message, used, 0) != used) finish(125);
    used = 0;
}

static _Noreturn void fail(const char *op, long value) {
    used = 0;
    text("OS156_ERROR op="); text(op);
    text(" value="); number(value);
    emit();
    finish(125);
}

static int equal(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

static long read_chunk(long fd, unsigned char *buf, long capacity) {
    long total = 0;
    while (total < capacity) {
        long n = call(read, fd, buf + total, capacity-total, 0);
        if (n < 0 || n > capacity-total) fail("read", n);
        if (!n) break;
        total += n;
    }
    return total;
}

#include "../../native/sha256.h"

static long open_input(const char *path) {
    long fd = call(openat, AT_FDCWD, path, O_RDONLY | O_NOFOLLOW, 0);
    if (fd < 3) fail(path, fd);
    return fd;
}

static void close_fd(long fd) {
    long result = call(close, fd, 0, 0, 0);
    if (result) fail("close", result);
}

static void digest(const char *path, char hex[65]) {
    long fd = open_input(path);
    sha256_file(fd, hex);
    close_fd(fd);
}

static void read_marker(char marker[50]) {
    long fd = open_input("marker");
    long n = read_chunk(fd, (unsigned char *)marker, 50);
    close_fd(fd);
    if (n > 0 && marker[n-1] == '\n') --n;
    if (n < 1 || n > 48) fail("marker-length", n);
    for (int i = 0; i < n; ++i) {
        char c = marker[i];
        if (!(('a' <= c && c <= 'z') || ('A' <= c && c <= 'Z') ||
              ('0' <= c && c <= '9') || c == '_' || c == '-')) fail("marker-byte", c);
    }
    marker[n] = 0;
}

static void challenge(char request[48]) {
    text("OS153_READY");
    emit();
    for (int i = 0; i < 48; ++i) {
        long result = call(read, 0, request+i, 1, 0);
        if (result != 1) fail("challenge", result);
        if (request[i] == '\n') {
            if (i <= 33 || request[32] != ' ') fail("syntax", i);
            request[i] = request[32] = 0;
            return;
        }
        if (!request[i]) fail("syntax", i);
    }
    fail("challenge-length", 48);
}

struct timespec { long sec, nsec; };

static long now(void) {
    struct timespec t;
    long result = call(clock_gettime, 1 /* CLOCK_MONOTONIC */, &t, 0, 0);
    if (result) fail("clock_gettime", result);
    return t.sec*1000000000L + t.nsec;
}

static void check_timer(const char *nonce) {
    struct timespec request = {0, 20000000};
    long before = now();
    long result = call(nanosleep, &request, 0, 0, 0);
    if (result) fail("nanosleep", result);
    long elapsed = now() - before;
    text("OS156_TIMER nonce="); text(nonce);
    text(" sleep_ns="); number(request.nsec);
    text(" elapsed_ns="); number(elapsed);
    emit();
    if (elapsed < request.nsec) fail("early-wake", elapsed);
}

/* Files are unlinked before clone. The parent keeps the original handles. */
static long capture(const char *path, long flags) {
    long fd = call(openat, AT_FDCWD, path, O_RDWR | O_CREAT | O_EXCL | flags, 0600);
    if (fd < 3) fail("capture", fd);
    long result = call(unlinkat, AT_FDCWD, path, 0, 0);
    if (result) fail("unlinkat", result);
    return fd;
}

static void redirect(long from, long to) {
    long result = call(dup3, from, to, 0, 0);
    if (result != to) fail("dup3", result);
    close_fd(from);
}

/* Keep the table free of absolute addresses. This is a static PIE. */
#define BIN "/run/os153/bin/"
#define PROBE BIN "probe"
struct fixture {
    char name[12], path[48], sha[65];
    int rejection;
};
static const struct fixture suite[] = {
    {"hello", "bin/hello-ac.elf", HELLO_SHA, 0},
    {"load", PROBE, "", 0},
    {"nointerp", BIN "nointerp", "", ENOENT},
    {"wrongarch", BIN "wrongarch", "", ENOEXEC},
    {"nolib", BIN "nolib", "", 0},
    {"tls", PROBE, "", 0},
    {"badtls", "/run/os153/bad/bin/probe", "", 0},
    {"threads", PROBE, "", 0},
    {"futex", PROBE, "", 0},
    {"wait", PROBE, "", 0},
    {"adopt", PROBE, "", 0},
    {"uds", PROBE, "", 0},
    {"rights", PROBE, "", 0},
    {"map", PROBE, "", 0},
    {"lock", PROBE, "", 0},
    {"joint", PROBE, "", 0},
    {"lifetime", PROBE, "", 0},
};
static const struct fixture controls[] = {
    {"extra", "bin/extra", EXTRA_SHA, 0},
    {"stderr", "bin/stderr", STDERR_SHA, 0},
    {"exit7", "bin/exit7", EXIT7_SHA, 0},
    {"fault", "bin/fault", FAULT_SHA, 0},
};
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))

static void file_record(const char *phase, const char *path, const char *expected) {
    char value[65];
    digest(path, value);
    text("OS156_FILE "); text(phase); put(' '); text(path); put(' '); text(value);
    emit();
    if (expected && !equal(value, expected)) fail("digest", -1);
}

/* The Nix store, ext4 and embedded SFS are read-only for the entire run.
 * Verify the whole published set on both sides of the run and verify the
 * selected executable additionally on both sides of every child. */
static void inventory(const char *phase, int linux_guest) {
    file_record(phase, "bin/supervise", 0); /* checked against the host manifest */
    file_record(phase, suite[0].path, suite[0].sha);
    if (!linux_guest) {
        for (unsigned i = 0; i < COUNT(controls); ++i)
            file_record(phase, controls[i].path, controls[i].sha);
    }
    for (unsigned i = 0; files[i][0][0]; ++i)
        file_record(phase, files[i][0], files[i][1]);
}

static void executable(const struct fixture *f, char value[65]) {
    const char *expected = f->sha;
    if (!*expected) {
        for (unsigned i = 0; files[i][0][0]; ++i)
            if (equal(files[i][0], f->path)) expected = files[i][1];
    }
    digest(f->path, value);
    if (!equal(value, expected)) fail("executable", -1);
}

static void make_pipe(int p[2], long flags) {
    long result = call(pipe2, p, flags, 0, 0);
    if (result || p[0] < 3 || p[1] < 3) fail("pipe2", result);
}

/* The exec error pipe is private to the immediate parent and child. A
 * rejected exec must return through this old code with the original
 * close-on-exec object still readable, writable and marked. A successful
 * exec removes the pipe writer and cannot report a kernel errno here. */
static long preserve(const char *nonce) {
    long fd = capture("/tmp/os156.exec", O_CLOEXEC);
    if (call(fcntl, fd, F_GETFD, 0, 0) != FD_CLOEXEC ||
        call(write, fd, nonce, 32, 0) != 32) fail("before-exec", fd);
    return fd;
}

static void rejected(long pipe_fd, long error, long proof, const char *nonce) {
    char buf[33];
    if (error >= 0 || call(fcntl, proof, F_GETFD, 0, 0) != FD_CLOEXEC ||
        call(write, proof, "!", 1, 0) != 1 ||
        call(pread64, proof, buf, sizeof buf, 0) != (long)sizeof buf ||
        buf[32] != '!') fail("after-exec", error);
    for (int i = 0; i < 32; ++i)
        if (buf[i] != nonce[i]) fail("exec-content", i);
    long record[2] = {-error, proof};
    if (call(write, pipe_fd, record, sizeof record, 0) != (long)sizeof record)
        fail("exec-pipe", pipe_fd);
    close_fd(proof);
    close_fd(pipe_fd);
    finish(0);
}

/* Aunix load stops after the constructor and before exiting main. The
 * observer reads the live PID's map and only then lets it proceed. */
struct channels {
    int ready[2], resume[2], error[2];
};

static void map_barrier(const struct channels *c) {
    long ready = call(fcntl, c->ready[1], F_DUPFD, 20, 0);
    long go = call(fcntl, c->resume[0], F_DUPFD, 20, 0);
    if (ready < 20 || go < 20) fail("barrier-fds", ready);
    close_fd(c->ready[0]); close_fd(c->ready[1]);
    close_fd(c->resume[0]); close_fd(c->resume[1]);
    redirect(ready, 8);
    redirect(go, 9);
}

static _Noreturn void child(const struct fixture *f, const char *nonce,
                            int linux_guest, const struct channels *c,
                            long out, long err) {
    report_fd = call(fcntl, 1, F_DUPFD_CLOEXEC, 10, 0);
    if (report_fd < 10) finish(125);
    redirect(out, 1);
    redirect(err, 2);
    if (c->ready[0]) map_barrier(c);
    long proof = -1;
    if (c->error[0]) {
        close_fd(c->error[0]);
        if (call(fcntl, c->error[1], F_GETFD, 0, 0) != FD_CLOEXEC)
            fail("exec-cloexec", -1);
        if (f->rejection) proof = preserve(nonce);
    }
    char env[39];
    for (int i = 0; i < 6; ++i) env[i] = "OS156="[i];
    for (int i = 0; i <= 32; ++i) env[6+i] = nonce[i];
    const char *argv[] = {f->path, f->name, nonce, linux_guest ? "linux" : "zcore", 0};
    const char *envp[] = {env, 0};
    if (*f->sha) argv[1] = 0; /* Keep the per-boot challenge even for static ELF. */
    long result = call(execve, f->path, argv, envp, 0);
    if (f->rejection) rejected(c->error[1], result, proof, nonce);
    fail("execve", result);
}

/* A single framed write per chunk, followed by an explicit length and EOF
 * in OS156_RESULT. Never forward raw program bytes to PL011. */
static void bytes(const char *which, long offset, const unsigned char *buf, long n) {
    text("OS156_IO "); text(which); put(' '); number(offset); put(' ');
    for (long i = 0; i < n; ++i) {
        put(digits[buf[i] >> 4]); put(digits[buf[i] & 15]);
    }
    emit();
}

static long maps(const struct channels *c, long pid) {
    close_fd(c->ready[1]);
    close_fd(c->resume[0]);
    char token;
    if (call(read, c->ready[0], &token, 1, 0) != 1 || token != 'M') fail("maps-ready", pid);
    close_fd(c->ready[0]);
    char path[64];
    text("/proc/"); number(pid); text("/maps");
    if (used >= sizeof path) fail("maps-path", pid);
    for (unsigned i = 0; i < used; ++i) path[i] = message[i];
    path[used] = 0; used = 0;
    long fd = open_input(path), total = 0;
    for (;;) {
        unsigned char buf[384];
        long n = read_chunk(fd, buf, sizeof buf);
        if (!n) break;
        bytes("maps", total, buf, n);
        total += n;
    }
    close_fd(fd);
    if (!total || call(write, c->resume[1], "K", 1, 0) != 1) fail("maps-resume", pid);
    close_fd(c->resume[1]);
    return total;
}

static long stream(long fd, const char *which, const char *expected, long length, int *ok) {
    long offset = 0;
    for (;;) {
        unsigned char buf[384];
        long n = call(pread64, fd, buf, sizeof buf, offset);
        if (n < 0 || n > (long)sizeof buf) fail("pread64", n);
        if (!n) break;
        if (expected) {
            for (long i = 0; i < n; ++i)
                if (offset+i >= length || buf[i] != expected[offset+i]) *ok = 0;
        }
        bytes(which, offset, buf, n);
        offset += n;
    }
    close_fd(fd);
    if (expected && offset != length) *ok = 0;
    return offset;
}

static int run(const struct fixture *f, const char *nonce, int linux_guest) {
    char hex[65];
    executable(f, hex);
    text("OS156_CASE case="); text(f->name);
    text(" path="); text(f->path);
    text(" sha256="); text(hex);
    emit();
    long out = capture("/tmp/os156.out", 0), err = capture("/tmp/os156.err", 0);
    struct channels c = {0};
    if (linux_guest && equal(f->name, "load")) {
        make_pipe(c.ready, 0);
        make_pipe(c.resume, 0);
    }
    int nolib = equal(f->name, "nolib");
    if (f->rejection || nolib) make_pipe(c.error, O_CLOEXEC);
    long pid = call(clone, SIGCHLD, 0, 0, 0);
    if (pid < 0) fail("clone", pid);
    if (!pid) child(f, nonce, linux_guest, &c, out, err);

    long mapped = c.ready[0] ? maps(&c, pid) : 0;
    long record[2] = {0, 0};
    if (c.error[0]) {
        close_fd(c.error[1]);
        /* Read through EOF before wait4. An errno record means the caller
         * retained its VM and close-on-exec descriptors. */
        unsigned char buf[sizeof record + 1];
        long n = read_chunk(c.error[0], buf, sizeof buf);
        close_fd(c.error[0]);
        if (n != 0 && n != (long)sizeof record) fail("exec-reply", n);
        for (long i = 0; i < n; ++i) ((unsigned char *)record)[i] = buf[i];
        text("OS156_EXEC child="); number(pid);
        text(" errno="); number(record[0]);
        text(" cloexec_fd="); number(record[1]);
        text(" bytes="); number(n); text(" eof=1");
        emit();
    }

    int status = -1;
    long waited = call(wait4, pid, &status, 0, 0);
    if (waited != pid || status == -1) fail("wait4", waited);
    executable(f, hex);
    int ok = status == (nolib ? (127 << 8) : 0) && record[0] == f->rejection &&
             (f->rejection ? record[1] >= 3 : record[1] == 0);
    long stdout_len = stream(out, "stdout", *f->sha ? "Hello, world!\n" : 0, 14, &ok);
    long stderr_len = stream(err, "stderr", nolib ? 0 : "", 0, &ok);
    if ((nolib || f->rejection) && stdout_len) ok = 0;
    if (nolib && !stderr_len) ok = 0;
    text("OS156_RESULT case="); text(f->name);
    text(" child="); number(pid);
    text(" waited="); number(waited);
    text(" status="); number(status);
    text(" rc="); number((status & 255) ? -1 : (status >> 8) & 255);
    text(" signal="); number(status & 127);
    text(" maps_len="); number(mapped);
    text(" stdout_len="); number(stdout_len); text(" stdout_eof=1");
    text(" stderr_len="); number(stderr_len); text(" stderr_eof=1");
    text(" sha256="); text(hex);
    emit();
    return ok;
}

_Noreturn void supervise(long argc, char **argv) {
    char request[48];
    const char *nonce, *name;
    int linux_guest = argc == 3 && equal(argv[2], "linux");
    if (argc == 1) {
        challenge(request);
        nonce = request;
        name = request + 33;
    } else if (linux_guest) {
        nonce = argv[1];
        name = "full";
    } else {
        fail("argc", argc);
    }
    for (int i = 0; i < 32; ++i) {
        char ch = nonce[i];
        if (!(('0' <= ch && ch <= '9') || ('a' <= ch && ch <= 'f'))) fail("nonce", i);
    }
    if (nonce[32]) fail("nonce", 32);
    long parent = call(getpid, 0, 0, 0, 0);
    if (parent < 1) fail("getpid", parent);
    char marker[50];
    read_marker(marker);
    text("OS156_START nonce="); text(nonce);
    text(" case="); text(name);
    text(" marker="); text(marker);
    text(" pid="); number(parent);
    emit();
    check_timer(nonce);
    inventory("before", linux_guest);
    int full = equal(name, "full"), ok = 1, count = 0;
    for (unsigned i = 0; i < COUNT(suite); ++i) {
        if (full || equal(name, suite[i].name)) {
            ++count;
            if (!run(&suite[i], nonce, linux_guest)) ok = 0;
        }
    }
    for (unsigned i = 0; i < COUNT(controls); ++i) {
        if (equal(name, controls[i].name)) {
            ++count;
            if (!run(&controls[i], nonce, linux_guest)) ok = 0;
        }
    }
    if (!count) fail("case", 0);
    inventory("after", linux_guest);
    text("OS156_END nonce="); text(nonce);
    text(" rc="); number(!ok);
    emit();
    finish(!ok);
}
