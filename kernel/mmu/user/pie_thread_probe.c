/* Standalone AArch64 ET_DYN PIE Multi-Thread + TLS + Futex Probe (`pie_thread_probe.elf`).
 * Verifies:
 *  1. Real ET_DYN PIE relocation (`R_AARCH64_RELATIVE`) of function pointers & string pointers
 *  2. Linux `SYS_clone(CLONE_VM | CLONE_THREAD | CLONE_SETTLS)` spawning a real shared-VM child thread
 *  3. Distinct per-thread hardware `TPIDR_EL0` TLS values preserved across context switches
 *  4. Linux `SYS_futex(FUTEX_WAIT / FUTEX_WAKE)` blocking & waking across threads
 *  5. Thread exit (`SYS_exit`) + process exit (`SYS_exit_group`) with zero leaked physical frames */
#include <stdint.h>
#include <stddef.h>

#define SYS_WRITE      64
#define SYS_EXIT       93
#define SYS_EXIT_GROUP 94
#define SYS_FUTEX      98
#define SYS_GETPID     172
#define SYS_GETTID     178
#define SYS_CLONE      220

#define CLONE_VM       0x00000100ULL
#define CLONE_THREAD   0x00010000ULL
#define CLONE_SETTLS   0x00080000ULL
#define FUTEX_WAIT     0
#define FUTEX_WAKE     1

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

static inline uint64_t read_tls(void)
{
    uint64_t v;
    __asm__ volatile("mrs %0, tpidr_el0" : "=r"(v));
    return v;
}

static inline void write_tls(uint64_t v)
{
    __asm__ volatile("msr tpidr_el0, %0" :: "r"(v));
}

/* Global pointer table forces real R_AARCH64_RELATIVE relocations in ET_DYN PIE! */
static uint64_t helper_compute(uint64_t x) { return x + 42ULL; }
typedef uint64_t (*compute_fn_t)(uint64_t);
static compute_fn_t volatile g_reloc_fn = helper_compute;
static const char *volatile g_reloc_banner = "PIE_THREAD_FUTEX_OK\n";

static uint64_t g_child_stack[256] __attribute__((aligned(16)));
static volatile uint32_t g_futex_word = 0u;
static volatile uint64_t g_child_seen_tls = 0ULL;
static volatile uint64_t g_child_seen_tid = 0ULL;
static volatile uint64_t g_child_seen_pid = 0ULL;

static _Noreturn void die_group(int code)
{
    lsys5(SYS_EXIT_GROUP, code, 0, 0, 0, 0);
    for (;;) {}
}

static void child_body(void)
{
    g_child_seen_tls = read_tls();
    g_child_seen_tid = (uint64_t)lsys5(SYS_GETTID, 0, 0, 0, 0, 0);
    g_child_seen_pid = (uint64_t)lsys5(SYS_GETPID, 0, 0, 0, 0, 0);

    /* Signal futex and wake main thread! */
    __atomic_store_n(&g_futex_word, 1u, __ATOMIC_RELEASE);
    (void)lsys5(SYS_FUTEX, (int64_t)(uintptr_t)&g_futex_word, FUTEX_WAKE, 1, 0, 0);

    /* Exit ONLY this child thread (shared aspace remains alive for main thread!) */
    lsys5(SYS_EXIT, 0, 0, 0, 0, 0);
    for (;;) {}
}

__attribute__((section(".text.entry")))
void _user_start(void)
{
    /* 1. Verify R_AARCH64_RELATIVE PIE relocations resolved cleanly! */
    if (g_reloc_fn(100ULL) != 142ULL) die_group(41);

    /* 2. Set main thread hardware TLS (TPIDR_EL0) */
    write_tls(0x1111AAAAULL);
    uint64_t main_pid = (uint64_t)lsys5(SYS_GETPID, 0, 0, 0, 0, 0);
    uint64_t main_tid = (uint64_t)lsys5(SYS_GETTID, 0, 0, 0, 0, 0);
    if (main_pid != main_tid) die_group(42);

    /* 3. Spawn child thread with CLONE_VM | CLONE_THREAD | CLONE_SETTLS */
    uint64_t child_sp = (uint64_t)(uintptr_t)&g_child_stack[256];
    int64_t rc = lsys5(SYS_CLONE,
                       (int64_t)(CLONE_VM | CLONE_THREAD | CLONE_SETTLS),
                       (int64_t)child_sp, 0, 0x2222BBBBULL, 0);
    if (rc < 0) die_group(43);
    if (rc == 0) {
        child_body();
    }

    /* 4. Main thread blocks in FUTEX_WAIT until child wakes it! */
    if (__atomic_load_n(&g_futex_word, __ATOMIC_ACQUIRE) == 0u) {
        int64_t frc = lsys5(SYS_FUTEX, (int64_t)(uintptr_t)&g_futex_word, FUTEX_WAIT, 0, 0, 0);
        if (frc != 0 && frc != -11) die_group(44);
    }

    /* 5. Verify main thread TLS survived context switch AND child observed distinct TLS/TID/same PID! */
    if (read_tls() != 0x1111AAAAULL) die_group(45);
    if (g_futex_word != 1u) die_group(46);
    if (g_child_seen_tls != 0x2222BBBBULL) die_group(47);
    if (g_child_seen_pid != main_pid || g_child_seen_tid == main_tid) die_group(48);

    /* 6. Print relocated PIE banner and exit cleanly */
    if (lsys5(SYS_WRITE, 1, (int64_t)(uintptr_t)g_reloc_banner, 20, 0, 0) != 20) die_group(49);
    die_group(0);
}
