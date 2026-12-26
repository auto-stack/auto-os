/* PLAN-127. Boot the Ubuntu 22.04 Weston 9 fbdev compositor on its own. */
#include <asm/unistd.h>

#define RUNTIME "/tmp/os127-weston"
#define WESTON "/usr/bin/weston"

static long syscall3(long nr, long a, long b, long c) {
    __asm__ volatile("syscall" : "+a"(nr)
                     : "D"(a), "S"(b), "d"(c)
                     : "rcx", "r11", "memory", "cc");
    return nr;
}

static _Noreturn void fail(long rc) {
    syscall3(__NR_exit_group, rc, 0, 0);
    __builtin_trap();
}

/* Build argv and envp without requiring the startup code of a C library. */
static void split(const char *s, const char **out, unsigned cap) {
    while (*s) {
        if (--cap == 0) fail(125);
        *out++ = s;
        while (*s++) {}
    }
    *out = 0;
}

__attribute__((force_align_arg_pointer)) _Noreturn void _start(void) {
    const char *argv[12], *envp[10];
    /* The fbdev backend uses Pixman directly in Weston 9. */
    split(WESTON "\0--backend=fbdev-backend.so\0--device=/dev/fb0\0--tty=1\0"
          "--shell=kiosk-shell.so\0--no-config\0--socket=wayland-0\0--idle-time=0\0",
          argv, 12);
    split("HOME=/root\0PATH=/usr/bin:/bin\0LANG=C\0XDG_RUNTIME_DIR=" RUNTIME "\0"
          "XKB_CONFIG_ROOT=/usr/share/X11/xkb\0"
          "LD_LIBRARY_PATH=/usr/lib/x86_64-linux-gnu/weston:/usr/lib/x86_64-linux-gnu\0",
          envp, 10);
    if (syscall3(__NR_mkdir, (long)RUNTIME, 0700, 0)) fail(125);
    static const char marker[] = "OS127_WESTON exec /usr/bin/weston fbdev /dev/fb0 tty=1 kiosk\n";
    syscall3(__NR_write, 1, (long)marker, sizeof marker - 1);
    syscall3(__NR_execve, (long)WESTON, (long)argv, (long)envp);
    fail(127);
}
