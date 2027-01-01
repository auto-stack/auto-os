/* Standalone ELF64 target executed via Linux `execve("/bin/exec_target", ...)` from AKFS. */
#include <stdint.h>
#include <stddef.h>

#define SYS_WRITE      64
#define SYS_EXIT_GROUP 94

static inline int64_t lsys3(int64_t nr, int64_t a0, int64_t a1, int64_t a2)
{
    register int64_t x0 __asm__("x0") = a0;
    register int64_t x1 __asm__("x1") = a1;
    register int64_t x2 __asm__("x2") = a2;
    register int64_t x8 __asm__("x8") = nr;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
    return x0;
}

static _Noreturn void die(int code)
{
    lsys3(SYS_EXIT_GROUP, code, 0, 0);
    for (;;) {}
}

static int str_eq(const char *a, const char *b)
{
    while (*a && *b) {
        if (*a++ != *b++) return 0;
    }
    return *a == *b;
}

void exec_target_main(const uint64_t *sp)
{
    uint64_t argc = sp[0];
    const char *const *argv = (const char *const *)(sp + 1);
    if (argc != 2ULL) die(81);
    if (!argv[0] || !argv[1]) die(82);
    if (!str_eq(argv[1], "hello-exec")) die(83);

    static const char MSG[] = "EXECVE_CHILD_OK\n";
    if (lsys3(SYS_WRITE, 1, (int64_t)(uintptr_t)MSG, sizeof(MSG) - 1) != (int64_t)(sizeof(MSG) - 1)) {
        die(84);
    }
    /* Return distinctive exit status 42 so parent's wait4() verifies wstatus == (42 << 8) */
    die(42);
}

__asm__(
    ".section .text.entry, \"ax\"\n"
    ".global _user_start\n"
    ".type _user_start, %function\n"
    "_user_start:\n"
    "    mov x0, sp\n"
    "    bl  exec_target_main\n"
    "1:  b   1b\n"
    ".previous\n"
);
