/* Standalone AArch64 Linux ABI Probe for AK-08:
 *  1. Persistent AKFS: getcwd, chdir("/tmp"), openat(O_CREAT|O_WRONLY), write, read, getdents64
 *  2. POSIX Signals: rt_sigaction(SIGUSR1) + kill(getpid(), SIGUSR1) + rt_sigreturn trampoline
 *  3. Hardware CoW fork() via clone(SIGCHLD, 0) + execve("/bin/exec_target", ...) + wait4() */
#include <stdint.h>
#include <stddef.h>

#define SYS_GETCWD      17
#define SYS_CHDIR       49
#define SYS_OPENAT      56
#define SYS_CLOSE       57
#define SYS_GETDENTS64  61
#define SYS_READ        63
#define SYS_WRITE       64
#define SYS_EXIT_GROUP  94
#define SYS_KILL        129
#define SYS_RT_SIGACTION 134
#define SYS_RT_SIGRETURN 139
#define SYS_GETPID      172
#define SYS_CLONE       220
#define SYS_EXECVE      221
#define SYS_WAIT4       260

#define AT_FDCWD   (-100)
#define O_RDONLY   0
#define O_WRONLY   1
#define O_CREAT    0100
#define O_TRUNC    01000
#define SIGUSR1    10
#define SIGCHLD    17
#define SA_RESTORER 0x04000000ULL

typedef struct {
    uint64_t sa_handler;
    uint64_t sa_flags;
    uint64_t sa_restorer;
    uint64_t sa_mask;
} linux_sigaction_t;

typedef struct {
    uint64_t d_ino;
    int64_t  d_off;
    uint16_t d_reclen;
    uint8_t  d_type;
    char     d_name[];
} linux_dirent64_t;

static inline int64_t lsys5(int64_t nr, int64_t a0, int64_t a1, int64_t a2, int64_t a3, int64_t a4)
{
    register int64_t x0 __asm__("x0") = a0;
    register int64_t x1 __asm__("x1") = a1;
    register int64_t x2 __asm__("x2") = a2;
    register int64_t x3 __asm__("x3") = a3;
    register int64_t x4 __asm__("x4") = a4;
    register int64_t x8 __asm__("x8") = nr;
    __asm__ volatile("svc #0"
                     : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x8)
                     : "memory");
    return x0;
}

static _Noreturn void die(int code)
{
    lsys5(SYS_EXIT_GROUP, code, 0, 0, 0, 0);
    for (;;) {}
}

static int str_eq(const char *a, const char *b)
{
    while (*a && *b) {
        if (*a++ != *b++) return 0;
    }
    return *a == *b;
}

static volatile uint64_t g_cow_var = 0x12345678ULL;
static volatile uint32_t g_sig_fired = 0u;
static volatile int      g_sig_num = 0;

static void usr1_handler(int sig)
{
    g_sig_num = sig;
    g_sig_fired += 1u;
}

extern void ak_sig_restorer(void);
__asm__(
    ".text\n"
    ".global ak_sig_restorer\n"
    ".type ak_sig_restorer, %function\n"
    "ak_sig_restorer:\n"
    "    mov x8, #139\n"
    "    svc #0\n"
    "1:  b   1b\n"
    ".previous\n"
);

__attribute__((section(".text.entry")))
void _user_start(void)
{
    /* 1. getcwd / chdir("/tmp") / persistent AKFS create + write + readback + getdents64 */
    char cwd[64];
    if (lsys5(SYS_GETCWD, (int64_t)(uintptr_t)cwd, sizeof(cwd), 0, 0, 0) < 0 || !str_eq(cwd, "/")) {
        die(51);
    }
    if (lsys5(SYS_CHDIR, (int64_t)(uintptr_t)"/tmp", 0, 0, 0, 0) != 0) die(52);
    if (lsys5(SYS_GETCWD, (int64_t)(uintptr_t)cwd, sizeof(cwd), 0, 0, 0) < 0 || !str_eq(cwd, "/tmp")) {
        die(53);
    }

    int64_t wfd = lsys5(SYS_OPENAT, AT_FDCWD, (int64_t)(uintptr_t)"persist.txt",
                        O_CREAT | O_WRONLY | O_TRUNC, 0644, 0);
    if (wfd < 3) die(54);
    static const char PDATA[] = "AKFS_PERSIST_OK\n";
    if (lsys5(SYS_WRITE, wfd, (int64_t)(uintptr_t)PDATA, sizeof(PDATA) - 1, 0, 0) != (int64_t)(sizeof(PDATA) - 1)) {
        die(55);
    }
    if (lsys5(SYS_CLOSE, wfd, 0, 0, 0, 0) != 0) die(56);

    int64_t rfd = lsys5(SYS_OPENAT, AT_FDCWD, (int64_t)(uintptr_t)"/tmp/persist.txt", O_RDONLY, 0, 0);
    if (rfd < 3) die(57);
    char rbuf[32];
    int64_t rlen = lsys5(SYS_READ, rfd, (int64_t)(uintptr_t)rbuf, sizeof(rbuf) - 1, 0, 0);
    if (rlen != (int64_t)(sizeof(PDATA) - 1)) die(58);
    rbuf[rlen] = '\0';
    if (!str_eq(rbuf, PDATA)) die(59);
    (void)lsys5(SYS_CLOSE, rfd, 0, 0, 0, 0);

    int64_t dfd = lsys5(SYS_OPENAT, AT_FDCWD, (int64_t)(uintptr_t)"/tmp", O_RDONLY, 0, 0);
    if (dfd < 3) die(60);
    uint8_t dbuf[256];
    int64_t dlen = lsys5(SYS_GETDENTS64, dfd, (int64_t)(uintptr_t)dbuf, sizeof(dbuf), 0, 0);
    if (dlen <= 0) die(61);
    int found_persist = 0;
    for (int64_t off = 0; off < dlen; ) {
        const linux_dirent64_t *de = (const linux_dirent64_t *)(const void *)(dbuf + off);
        if (de->d_reclen == 0u) break;
        if (str_eq(de->d_name, "persist.txt")) { found_persist = 1; break; }
        off += de->d_reclen;
    }
    (void)lsys5(SYS_CLOSE, dfd, 0, 0, 0, 0);
    if (!found_persist) die(62);

    /* 2. POSIX Signals: rt_sigaction(SIGUSR1) + kill(getpid(), SIGUSR1) -> EL0 handler + rt_sigreturn */
    linux_sigaction_t sa = {
        .sa_handler = (uint64_t)(uintptr_t)usr1_handler,
        .sa_flags = SA_RESTORER,
        .sa_restorer = (uint64_t)(uintptr_t)ak_sig_restorer,
        .sa_mask = 0ULL
    };
    if (lsys5(SYS_RT_SIGACTION, SIGUSR1, (int64_t)(uintptr_t)&sa, 0, 8, 0) != 0) die(63);
    int64_t mypid = lsys5(SYS_GETPID, 0, 0, 0, 0, 0);
    if (lsys5(SYS_KILL, mypid, SIGUSR1, 0, 0, 0) != 0) die(64);
    if (g_sig_fired != 1u || g_sig_num != SIGUSR1) die(65);

    /* 3. Hardware CoW fork() + execve("/bin/exec_target") + wait4() */
    int64_t pid = lsys5(SYS_CLONE, SIGCHLD, 0, 0, 0, 0);
    if (pid < 0) die(66);
    if (pid == 0) {
        /* Child writes to shared CoW page -> triggers real ARM64 CoW permission fault! */
        g_cow_var = 0xCAFEBABEULL;
        if (g_cow_var != 0xCAFEBABEULL) die(67);

        const char *argv[3] = { "exec_target", "hello-exec", NULL };
        const char *envp[1] = { NULL };
        (void)lsys5(SYS_EXECVE, (int64_t)(uintptr_t)"/bin/exec_target",
                    (int64_t)(uintptr_t)argv, (int64_t)(uintptr_t)envp, 0, 0);
        die(68);
    }

    int32_t wstatus = 0;
    int64_t wrc = lsys5(SYS_WAIT4, pid, (int64_t)(uintptr_t)&wstatus, 0, 0, 0);
    if (wrc != pid) die(69);
    if (((wstatus >> 8) & 0xff) != 42) die(70);
    /* Verify parent's CoW page was NOT overwritten by child! */
    if (g_cow_var != 0x12345678ULL) die(71);

    static const char OK[] = "PROC_FS_COW_SIG_OK\n";
    if (lsys5(SYS_WRITE, 1, (int64_t)(uintptr_t)OK, sizeof(OK) - 1, 0, 0) != (int64_t)(sizeof(OK) - 1)) {
        die(72);
    }
    die(0);
}
