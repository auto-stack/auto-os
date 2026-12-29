/* PLAN-153. Linux AArch64 syscall ABI, no C library or dynamic loader. */
#include <asm/signal.h>
#include <asm/unistd.h>
#include <linux/fcntl.h>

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
    text("OS153_ERROR op="); text(op);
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

#include "sha256.h"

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
    text("OS153_TIMER nonce="); text(nonce);
    text(" sleep_ns="); number(request.nsec);
    text(" elapsed_ns="); number(elapsed);
    emit();
    if (elapsed < request.nsec) fail("early-wake", elapsed);
}

/* Files are unlinked before clone. The parent keeps the original handles. */
static long capture(const char *path) {
    long fd = call(openat, AT_FDCWD, path, O_RDWR | O_CREAT | O_EXCL, 0600);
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

static _Noreturn void child(const char *path, long out, long err) {
    /* Retain a separate channel for the errno if execve returns. */
    long copy = call(fcntl, 1, F_DUPFD_CLOEXEC, 3, 0);
    if (copy < 3) fail("fcntl", copy);
    report_fd = copy;
    redirect(out, 1);
    redirect(err, 2);
    const char *argv[] = {path, 0}, *envp[] = {0};
    fail("execve", call(execve, path, argv, envp, 0));
}

/* Always read again after the expected byte count. Only a zero-byte read
 * attests EOF. A capture too large for one record fails closed. */
static int stream(long fd, const char *expected, long length) {
    long offset = 0;
    int matches = 1;
    for (;;) {
        unsigned char buf[128];
        long n = call(pread64, fd, buf, sizeof buf, offset);
        if (n < 0 || n > (long)sizeof buf) fail("pread64", n);
        if (!n) break;
        if (offset+n > 160) fail("stream-limit", offset+n);
        for (long i = 0; i < n; ++i) {
            if (offset >= length || buf[i] != expected[offset]) matches = 0;
            ++offset;
            put(digits[buf[i] >> 4]); put(digits[buf[i] & 15]);
        }
    }
    close_fd(fd);
    return matches && offset == length;
}

struct program { char name[8], path[20], hash[65]; };
static const struct program programs[] = {
    {"hello", "bin/hello-ac.elf", HELLO_SHA},
    {"extra", "bin/extra", EXTRA_SHA},
    {"stderr", "bin/stderr", STDERR_SHA},
    {"exit7", "bin/exit7", EXIT7_SHA},
    {"fault", "bin/fault", FAULT_SHA},
};

_Noreturn void supervise(long argc, char **argv) {
    char request[48];
    const char *nonce, *name;
    if (argc == 1) {
        challenge(request);
        nonce = request;
        name = request + 33;
    } else if (argc == 3 && equal(argv[2], "linux")) {
        nonce = argv[1];
        name = "hello";
    } else {
        fail("argc", argc);
    }
    for (int i = 0; i < 32; ++i) {
        char c = nonce[i];
        if (!(('0' <= c && c <= '9') || ('a' <= c && c <= 'f'))) fail("nonce", i);
    }
    if (nonce[32]) fail("nonce", 32);
    const struct program *program = 0;
    for (unsigned i = 0; i < sizeof programs / sizeof *programs; ++i)
        if (equal(name, programs[i].name)) program = &programs[i];
    if (!program) fail("case", -1);

    long parent = call(getpid, 0, 0, 0, 0);
    if (parent < 1) fail("getpid", parent);
    char marker[50], hex[65];
    read_marker(marker);
    digest(program->path, hex);
    text("OS153_START nonce="); text(nonce);
    text(" case="); text(name);
    text(" marker="); text(marker);
    text(" pid="); number(parent);
    text(" path="); text(program->path);
    text(" sha256="); text(hex);
    emit();
    if (!equal(hex, program->hash)) fail("sha256", -1);
    check_timer(nonce);

    long out = capture("/tmp/os153.out");
    long err = capture("/tmp/os153.err");
    long pid = call(clone, SIGCHLD, 0, 0, 0);
    if (pid < 0) fail("clone", pid);
    if (!pid) child(program->path, out, err);
    int status = -1;
    long waited = call(wait4, pid, &status, 0, 0);
    if (waited != pid || status == -1) fail("wait4", waited);
    digest(program->path, hex);
    if (!equal(hex, program->hash)) fail("sha256-after", -1);

    text("OS153_END nonce="); text(nonce);
    text(" child="); number(pid);
    text(" waited="); number(waited);
    text(" status="); number(status);
    text(" rc="); number((status & 255) ? -1 : (status >> 8) & 255);
    text(" signal="); number(status & 127);
    text(" stdout_hex=");
    int out_ok = stream(out, "Hello, world!\n", 14);
    text(" stdout_eof=1 stderr_hex=");
    int err_ok = stream(err, "", 0);
    text(" stderr_eof=1");
    emit();
    finish(out_ok && err_ok && status == 0 ? 0 : 1);
}
