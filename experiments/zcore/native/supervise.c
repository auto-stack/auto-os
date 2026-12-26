/* PLAN-127 V-02. Linux x86-64, no libc. See README.md for the host check.
 * The kernel log must independently confirm a normal child exit. Upstream
 * zCore can report wait status 0 after a fault, even after correct output.
 */
#include <asm/fcntl.h>
#include <asm/unistd.h>

#ifndef PROGRAM
#define PROGRAM "/bin/hello-ac.elf"
#endif
#ifndef CAPTURE_DIR
#define CAPTURE_DIR "/tmp"
#endif

static long syscall4(long nr, long a, long b, long c, long d) {
    register long r10 __asm__("r10") = d;
    __asm__ volatile("syscall" : "+a"(nr)
                     : "D"(a), "S"(b), "d"(c), "r"(r10)
                     : "rcx", "r11", "memory", "cc");
    return nr;
}

#define call(name, a, b, c) syscall4(__NR_##name, (long)(a), (long)(b), (long)(c), 0)

static _Noreturn void finish(int code) {
    call(exit_group, code, 0, 0);
    __builtin_trap();
}

static void emit(const char *s, long size) {
    while (size > 0) {
        long n = call(write, 1, s, size);
        if (n <= 0 || n > size) finish(125);
        s += n;
        size -= n;
    }
}

#define text(s) emit(s, sizeof(s) - 1)

static void number(long value) {
    char buf[24], *end = buf + sizeof buf, *p = end;
    unsigned long x = value < 0 ? -(unsigned long)value : (unsigned long)value;
    do {
        *--p = '0' + x % 10;
        x /= 10;
    } while (x);
    if (value < 0) *--p = '-';
    emit(p, end - p);
}

/* Keep open handles across fork. Exclusive creation and immediate unlink
 * prevent stale output or replacement by a different file after exec. */
static long capture(const char *path) {
    long fd = call(open, path, O_RDWR | O_CREAT | O_EXCL, 0600);
    if (fd < 3 || call(unlink, path, 0, 0) != 0) {
        text("OS127_NATIVE_ERROR capture\n");
        finish(125);
    }
    return fd;
}

static void redirect(long fd, int target) {
    if (call(dup2, fd, target, 0) != target || call(close, fd, 0, 0) != 0)
        finish(126);
}

/* Use explicit offsets. zCore's dup2 copies the file offset, Linux shares it.
 * Compare through EOF, including bytes after the expected final newline. */
static int stream(long fd, const char *expected, long length) {
    static const char hex[] = "0123456789abcdef";
    unsigned char bytes[128];
    char encoded[2 * sizeof bytes];
    long offset = 0;
    int match = 1;
    for (;;) {
        long n = syscall4(__NR_pread64, fd, (long)bytes, sizeof bytes, offset);
        if (n < 0 || n > (long)sizeof bytes) {
            text("\nOS127_NATIVE_ERROR pread64\n");
            finish(125);
        }
        if (!n) return match && offset == length;
        for (long i = 0; i < n; ++i) {
            if (offset >= length || bytes[i] != expected[offset]) match = 0;
            ++offset;
            encoded[2*i] = hex[bytes[i] >> 4];
            encoded[2*i+1] = hex[bytes[i] & 15];
        }
        emit(encoded, 2*n);
    }
}

__attribute__((force_align_arg_pointer)) _Noreturn void _start(void) {
    long out = capture(CAPTURE_DIR "/os127.out");
    long err = capture(CAPTURE_DIR "/os127.err");
    long pid = call(fork, 0, 0, 0);
    if (!pid) {
        const char *argv[] = {PROGRAM, 0}, *envp[] = {0};
        redirect(out, 1);
        redirect(err, 2);
        call(execve, PROGRAM, argv, envp);
        finish(127);
    }
    int status = -1;
    if (pid < 0 || call(wait4, pid, &status, 0) != pid || status == -1) {
        text("OS127_NATIVE_ERROR fork/wait4\n");
        finish(125);
    }
    /* Report the raw word too, so deviations from the Linux wait ABI remain
     * visible. Never normalize a nonzero wait status to success. */
    text("OS127_NATIVE pid="); number(pid);
    text(" wait_status="); number(status);
    text(" rc="); number((status & 255) ? -1 : (status >> 8) & 255);
    text(" signal="); number(status & 127);
    text(" stdout_hex=");
    int stdout_ok = stream(out, "Hello, world!\n", 14);
    text(" stderr_hex=");
    int stderr_ok = stream(err, "", 0);
    int match = stdout_ok && stderr_ok && status == 0;
    text(" matched="); number(match); text("\n");
    finish(match ? 0 : 1);
}
