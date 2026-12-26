/* PLAN-127. Freestanding x86-64 ROOTPROC, one D06 invocation per cold boot. */
#include <asm/unistd.h>

#define ROOT "/opt/autoos"
#define GNU_ROOT "/opt/autoos-gnu"
#define RUNTIME "/tmp/os127-runtime"

/* The initial stack contains argc followed by argv. Keep its original address
 * before aligning the stack for the C calling convention. */
__asm__(".text\n.globl _start\n_start:\n"
        "mov %rsp,%rdi\n"
        "and $-16,%rsp\n"
        "call run\n"
        "ud2\n");

static long syscall3(long nr, long a, long b, long c) {
    __asm__ volatile("syscall" : "+a"(nr)
                     : "D"(a), "S"(b), "d"(c)
                     : "rcx", "r11", "memory", "cc");
    return nr;
}

static _Noreturn void finish(int rc) {
    syscall3(__NR_exit_group, rc, 0, 0);
    __builtin_trap();
}

static int equal(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

/* All fields are fixed, space-free strings or checked mode names. */
static void line(const char *label, const char *const *args) {
    char buf[1024];
    long n = 0;
    for (;;) {
        while (*label) {
            if (n >= (long)sizeof buf - 1) finish(125);
            buf[n++] = *label++;
        }
        if (!*args) break;
        if (n >= (long)sizeof buf - 1) finish(125);
        buf[n++] = ' ';
        label = *args++;
    }
    buf[n++] = '\n';
    if (syscall3(__NR_write, 1, (long)buf, n) != n) finish(125);
}

#ifndef INSPECT_ONLY
static _Noreturn void failed(const char *op, long result, int code) {
    char digits[24], *p = digits + sizeof digits;
    *--p = 0;
    unsigned long error = -(unsigned long)result;
    do {
        *--p = '0' + error % 10;
        error /= 10;
    } while (error);
    line("OS127_LAUNCH_ERROR", (const char *[]){op, "errno", p, 0});
    finish(code);
}
#endif

_Noreturn void run(const long *stack) {
    const char *const *args = (const char *const *)(stack + 1);
    if (stack[0] != 3 ||
        !(equal(args[1], "independent") || equal(args[1], "rq")) ||
        !(equal(args[2], "verify") || equal(args[2], "launch"))) {
        line("OS127_LAUNCH_ERROR invalid arguments", (const char *[]){0});
        finish(64);
    }
    const char *argv[] = {
        ROOT "/bin/ui-desktop", "--launch-installed", "counter",
        "--render-mode", args[1],
        "--packages-root", ROOT "/share/autoos/packages",
        "--release-manifest", ROOT "/share/autoos/releases/counter.release.json",
        equal(args[2], "verify") ? "--verify-only" : 0, 0
    };
    /* Build the pointers at runtime. A constant pointer table would need
     * R_X86_64_RELATIVE fixups before this freestanding entry could use it. */
    static const char env[] =
        "PATH=/usr/sbin:/usr/bin:/sbin:/bin\0HOME=/root\0"
        "XDG_RUNTIME_DIR=" RUNTIME "\0WAYLAND_DISPLAY=wayland-0\0"
        "AUTO_OS_RQHOST_LAUNCHER=" ROOT "/libexec/autoos/tools-checked-av/bin/auto-ui-tool\0"
        /* Keep in sync with the frozen /opt/autoos-gnu/env.sh. */
        "LD_LIBRARY_PATH=" GNU_ROOT "/lib\0"
        "FONTCONFIG_FILE=" GNU_ROOT "/fonts.conf\0"
        "XKB_CONFIG_ROOT=" GNU_ROOT "/share/xkeyboard-config-2\0"
        "XCOMPOSEFILE=" GNU_ROOT "/share/X11/locale/en_US.UTF-8/Compose\0"
        "XDG_DATA_DIRS=" GNU_ROOT "/share:/usr/local/share:/usr/share\0"
        "LOCPATH=" GNU_ROOT "/lib/locale\0LANG=C.UTF-8\0ICED_BACKEND=tiny-skia\0";
    const char *envp[16];
    unsigned count = 0;
    for (const char *p = env; *p;) {
        if (count == sizeof envp / sizeof *envp - 1) finish(125);
        envp[count++] = p;
        while (*p++) {}
    }
    envp[count] = 0;
    line("OS127_LAUNCH argv", argv);
    line("OS127_LAUNCH env", envp);
#ifdef INSPECT_ONLY
    finish(0);
#else
    long result = syscall3(__NR_mkdir, (long)RUNTIME, 0700, 0);
    if (result) failed("mkdir", result, 125);
    result = syscall3(__NR_execve, (long)argv[0], (long)argv, (long)envp);
    failed("execve", result, 127);
#endif
}
