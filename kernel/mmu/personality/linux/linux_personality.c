/* AutoKernel MMU: Pluggable Linux AArch64 Personality (AK-04 + AK-05 + AK-06).
 * Implements ET_DYN PIE, mmap/munmap (W^X), brk, per-process FD table, pipe2,
 * dup/dup3, openat/fstat/read/write/close, clone(CLONE_VM|CLONE_THREAD|CLONE_SETTLS),
 * per-thread TPIDR_EL0 TLS, futex(WAIT/WAKE), getpid/gettid, clock_gettime, exit/exit_group. */
#include "linux_personality.h"

#if CONFIG_LINUX_PERSONALITY

#include "elf64.h"
#include "akfs.h"
#include "net_stack.h"
#include "palloc.h"
#include "gicv3.h"
#include "uart.h"

/* Linux AArch64 syscall numbers (asm-generic/unistd.h) */
#define LINUX_SYS_GETCWD          17ULL
#define LINUX_SYS_DUP             23ULL
#define LINUX_SYS_DUP3            24ULL
#define LINUX_SYS_FCNTL           25ULL
#define LINUX_SYS_IOCTL           29ULL
#define LINUX_SYS_UNLINKAT        35ULL
#define LINUX_SYS_CHDIR           49ULL
#define LINUX_SYS_OPENAT          56ULL
#define LINUX_SYS_CLOSE           57ULL
#define LINUX_SYS_PIPE2           59ULL
#define LINUX_SYS_GETDENTS64      61ULL
#define LINUX_SYS_LSEEK           62ULL
#define LINUX_SYS_READ            63ULL
#define LINUX_SYS_WRITE           64ULL
#define LINUX_SYS_WRITEV          66ULL
#define LINUX_SYS_SENDFILE        71ULL
#define LINUX_SYS_PPOLL           73ULL
#define LINUX_SYS_READLINKAT      78ULL
#define LINUX_SYS_NEWFSTATAT      79ULL
#define LINUX_SYS_FSTAT           80ULL
#define LINUX_SYS_EXIT            93ULL
#define LINUX_SYS_EXIT_GROUP      94ULL
#define LINUX_SYS_SET_TID_ADDRESS 96ULL
#define LINUX_SYS_FUTEX           98ULL
#define LINUX_SYS_SET_ROBUST_LIST 99ULL
#define LINUX_SYS_CLOCK_GETTIME   113ULL
#define LINUX_SYS_SCHED_YIELD     124ULL
#define LINUX_SYS_KILL            129ULL
#define LINUX_SYS_RT_SIGACTION    134ULL
#define LINUX_SYS_RT_SIGPROCMASK  135ULL
#define LINUX_SYS_RT_SIGRETURN    139ULL
#define LINUX_SYS_SETGID          144ULL
#define LINUX_SYS_SETUID          146ULL
#define LINUX_SYS_UNAME           160ULL
#define LINUX_SYS_PRCTL           167ULL
#define LINUX_SYS_GETPID          172ULL
#define LINUX_SYS_GETPPID         173ULL
#define LINUX_SYS_GETUID          174ULL
#define LINUX_SYS_GETEUID         175ULL
#define LINUX_SYS_GETGID          176ULL
#define LINUX_SYS_GETEGID         177ULL
#define LINUX_SYS_GETTID          178ULL
#define LINUX_SYS_SOCKET          198ULL
#define LINUX_SYS_BIND            200ULL
#define LINUX_SYS_GETSOCKNAME     204ULL
#define LINUX_SYS_SENDTO          206ULL
#define LINUX_SYS_RECVFROM        207ULL
#define LINUX_SYS_BRK             214ULL
#define LINUX_SYS_MUNMAP          215ULL
#define LINUX_SYS_CLONE           220ULL
#define LINUX_SYS_EXECVE          221ULL
#define LINUX_SYS_MMAP            222ULL
#define LINUX_SYS_MPROTECT        226ULL
#define LINUX_SYS_WAIT4           260ULL
#define LINUX_SYS_PRLIMIT64       261ULL
#define LINUX_SYS_GETRANDOM       278ULL
#define LINUX_SYS_RSEQ            293ULL

/* Linux errno (negated) */
#define LINUX_EPERM   (-1LL)
#define LINUX_ENOENT  (-2LL)
#define LINUX_ESRCH   (-3LL)
#define LINUX_EBADF   (-9LL)
#define LINUX_ECHILD  (-10LL)
#define LINUX_EAGAIN  (-11LL)
#define LINUX_ENOMEM  (-12LL)
#define LINUX_EFAULT  (-14LL)
#define LINUX_ENOTDIR (-20LL)
#define LINUX_EISDIR  (-21LL)
#define LINUX_EINVAL  (-22LL)
#define LINUX_EMFILE  (-24LL)
#define LINUX_ENOTTY  (-25LL)
#define LINUX_ENOSYS  (-38LL)

#define LINUX_O_ACCMODE  0x3ULL
#define LINUX_O_WRONLY   0x1ULL
#define LINUX_O_RDWR     0x2ULL
#define LINUX_O_CREAT    0100ULL
#define LINUX_O_TRUNC    01000ULL
#define LINUX_O_APPEND   02000ULL
#define LINUX_PTE_COW    (1ULL << 55)

/* Linux clone & futex constants */
#define CLONE_VM      0x00000100ULL
#define CLONE_THREAD  0x00010000ULL
#define CLONE_SETTLS  0x00080000ULL

#define FUTEX_WAIT    0u
#define FUTEX_WAKE    1u
#define FUTEX_CMD_MASK 0x7fu

/* Linux mmap flags/prot */
#define PROT_READ   1ULL
#define PROT_WRITE  2ULL
#define PROT_EXEC   4ULL
#define MAP_ANONYMOUS 0x20ULL

#define AT_NULL   0ULL
#define AT_PHDR   3ULL
#define AT_PHENT  4ULL
#define AT_PHNUM  5ULL
#define AT_PAGESZ 6ULL
#define AT_BASE   7ULL
#define AT_ENTRY  9ULL
#define AT_UID    11ULL
#define AT_EUID   12ULL
#define AT_GID    13ULL
#define AT_EGID   14ULL
#define AT_HWCAP  16ULL
#define AT_RANDOM 25ULL

#define LINUX_MAX_FDS     24u
#define LINUX_MAX_PIPES   4u
#define LINUX_PIPE_BUF    256u
#define LINUX_BRK_BASE    0x00A00000ULL
#define LINUX_BRK_LIMIT   0x04000000ULL
#define LINUX_MMAP_BASE   0x14000000ULL
#define LINUX_MMAP_LIMIT  0x1C000000ULL
#define LINUX_STACK_BASE  0x10008000ULL
#define LINUX_STACK_PAGES 4u /* 16 KiB user stack for full glibc static busybox */

typedef enum {
    FD_NONE      = 0,
    FD_CONSOLE   = 1,
    FD_PIPE_R    = 2,
    FD_PIPE_W    = 3,
    FD_VFS_RO    = 4,
    FD_AKFS_FILE = 5,
    FD_AKFS_DIR  = 6,
    FD_SOCKET    = 7
} linux_fd_kind_t;

typedef struct {
    linux_fd_kind_t kind;
    uint32_t        obj_idx;
    uint32_t        offset;
    uint32_t        flags;
} linux_fd_t;

typedef struct {
    uint8_t  used;
    uint8_t  readers;
    uint8_t  writers;
    uint8_t  reserved;
    uint32_t head;
    uint32_t tail;
    uint8_t  buf[LINUX_PIPE_BUF];
} linux_pipe_t;

typedef struct {
    uint64_t   brk_cur;
    uint64_t   brk_mapped_end;
    uint64_t   mmap_next;
    char       cwd[AKFS_PATH_MAX];
    linux_fd_t fds[LINUX_MAX_FDS];
} linux_proc_t;

typedef struct {
    const char *path;
    const char *content;
    uint32_t    size;
} linux_vfs_entry_t;

static const char VFS_RELEASE_TEXT[] = "AutoKernel-MMU 0.8 (aarch64; akfs; cow-fork; execve; signals)\n";

static const linux_vfs_entry_t g_vfs_files[] = {
    { "/etc/autokernel-release", VFS_RELEASE_TEXT, sizeof(VFS_RELEASE_TEXT) - 1u },
};

static linux_proc_t g_lprocs[AK_MMU_MAX_DOMAINS];
static linux_pipe_t g_pipes[LINUX_MAX_PIPES];
static char         g_interp_path[48];
static uint8_t      g_interp_elf[16384] __attribute__((aligned(4096)));
static size_t       g_interp_len = 0u;
static uint8_t      g_exec_elf_buf[2097152] __attribute__((aligned(4096)));
static ak_spinlock_t g_exec_buf_lock = { 0u };

volatile uint64_t g_linux_syscalls = 0ULL;
volatile uint64_t g_linux_stdout_bytes = 0ULL;
volatile uint64_t g_linux_mmap_pages = 0ULL;
volatile uint64_t g_linux_munmap_pages = 0ULL;
volatile uint64_t g_linux_wx_denied = 0ULL;
volatile uint64_t g_linux_pipes_created = 0ULL;
volatile uint64_t g_linux_pie_relocs = 0ULL;
volatile uint64_t g_linux_interp_loads = 0ULL;
volatile uint64_t g_linux_clones = 0ULL;
volatile uint64_t g_linux_forks = 0ULL;
volatile uint64_t g_linux_execs = 0ULL;
volatile uint64_t g_linux_signals = 0ULL;
volatile uint64_t g_linux_futex_wakes = 0ULL;
char g_linux_stdout_buf[1024];

static uint64_t linux_user_va_to_pa(ak_pagetable_t *pt, uint64_t va, int require_write)
{
    if (!pt || !pt->l1_pa) return 0ULL;
    uint64_t l1_idx = (va >> 30) & 0x1ffULL;
    uint64_t l2_idx = (va >> 21) & 0x1ffULL;
    uint64_t l3_idx = (va >> 12) & 0x1ffULL;
    if (l1_idx != 0ULL || (l2_idx >= 64ULL && l2_idx < 96ULL)) return 0ULL;
    uint64_t *l1 = (uint64_t *)(uintptr_t)pt->l1_pa;
    if ((l1[0] & 0x3ULL) != 0x3ULL) return 0ULL;
    uint64_t *l2 = (uint64_t *)(uintptr_t)(l1[0] & 0x0000FFFFFFFFF000ULL);
    if ((l2[l2_idx] & 0x3ULL) != 0x3ULL) return 0ULL;
    uint64_t *l3 = (uint64_t *)(uintptr_t)(l2[l2_idx] & 0x0000FFFFFFFFF000ULL);
    uint64_t pte = l3[l3_idx];
    if ((pte & 0x3ULL) != 0x3ULL) return 0ULL;
    uint64_t ap = (pte >> 6) & 0x3ULL;
    if (require_write) {
        if (ap != 1ULL) {
            /* Transparently resolve CoW when kernel writes to a CoW user buffer (e.g., wait4/read)! */
            if ((pte & LINUX_PTE_COW) != 0ULL && mmu_handle_cow_fault(pt, va) == AK_OK) {
                pte = l3[l3_idx];
                ap = (pte >> 6) & 0x3ULL;
            }
            if (ap != 1ULL) return 0ULL;
        }
    } else {
        if (ap != 1ULL && ap != 3ULL) return 0ULL;
    }
    return (pte & 0x0000FFFFFFFFF000ULL) | (va & 0xfffULL);
}

static int copy_from_user(const ak_domain_t *dom, void *dst, uint64_t user_va, size_t len)
{
    uint8_t *out = (uint8_t *)dst;
    for (size_t i = 0; i < len; ++i) {
        uint64_t pa = linux_user_va_to_pa(&dom->aspace->pt, user_va + i, 0);
        if (pa == 0ULL) return -1;
        out[i] = *(const uint8_t *)(uintptr_t)pa;
    }
    return 0;
}

static int copy_to_user(const ak_domain_t *dom, uint64_t user_va, const void *src, size_t len)
{
    const uint8_t *in = (const uint8_t *)src;
    for (size_t i = 0; i < len; ++i) {
        uint64_t pa = linux_user_va_to_pa(&dom->aspace->pt, user_va + i, 1);
        if (pa == 0ULL) return -1;
        *(uint8_t *)(uintptr_t)pa = in[i];
    }
    return 0;
}

static int copy_cstr_from_user(const ak_domain_t *dom, char *dst, size_t cap, uint64_t user_va)
{
    for (size_t i = 0; i + 1u < cap; ++i) {
        uint64_t pa = linux_user_va_to_pa(&dom->aspace->pt, user_va + i, 0);
        if (pa == 0ULL) return -1;
        char c = *(const char *)(uintptr_t)pa;
        dst[i] = c;
        if (c == '\0') return 0;
    }
    dst[cap - 1u] = '\0';
    return -1;
}

static int cstr_eq(const char *a, const char *b)
{
    while (*a && *b) {
        if (*a++ != *b++) return 0;
    }
    return *a == *b;
}

static int alloc_fd(linux_proc_t *lp, uint32_t min_fd)
{
    for (uint32_t i = min_fd; i < LINUX_MAX_FDS; ++i) {
        if (lp->fds[i].kind == FD_NONE) return (int)i;
    }
    return -1;
}

static void close_fd_slot(linux_proc_t *lp, uint32_t fd)
{
    if (fd >= LINUX_MAX_FDS) return;
    linux_fd_t *slot = &lp->fds[fd];
    if (slot->kind == FD_PIPE_R || slot->kind == FD_PIPE_W) {
        if (slot->obj_idx < LINUX_MAX_PIPES) {
            linux_pipe_t *p = &g_pipes[slot->obj_idx];
            if (slot->kind == FD_PIPE_R && p->readers > 0u) p->readers -= 1u;
            if (slot->kind == FD_PIPE_W && p->writers > 0u) p->writers -= 1u;
            if (p->readers == 0u && p->writers == 0u) p->used = 0u;
        }
    } else if (slot->kind == FD_SOCKET) {
        net_udp_close((int)slot->obj_idx);
    }
    slot->kind = FD_NONE;
    slot->obj_idx = 0u;
    slot->offset = 0u;
}

static void linux_proc_init(uint32_t tgid)
{
    linux_proc_t *lp = &g_lprocs[tgid];
    for (size_t i = 0; i < sizeof(*lp); ++i) ((uint8_t *)lp)[i] = 0u;
    lp->brk_cur = LINUX_BRK_BASE;
    lp->brk_mapped_end = LINUX_BRK_BASE;
    lp->mmap_next = LINUX_MMAP_BASE;
    lp->cwd[0] = '/';
    lp->cwd[1] = '\0';
    lp->fds[0].kind = FD_CONSOLE;
    lp->fds[1].kind = FD_CONSOLE;
    lp->fds[2].kind = FD_CONSOLE;
}

static void linux_notify_parent_exit_locked(ak_domain_t *child)
{
    if (!child || child->parent_id == 0u || child->parent_id >= AK_MMU_MAX_DOMAINS) return;
    ak_domain_t *parent = &g_domains[child->parent_id];
    if (parent->state == DOM_WAIT_CHILD &&
        (parent->wait_target_pid == -1 || parent->wait_target_pid == (int32_t)child->id)) {
        int32_t wstatus = child->exit_sig
                              ? (int32_t)(child->exit_sig & 0x7fu)
                              : (int32_t)((child->exit_code & 0xffLL) << 8);
        if (parent->wait_status_uaddr != 0ULL && parent->aspace != NULL) {
            (void)copy_to_user(parent, parent->wait_status_uaddr, &wstatus, sizeof(wstatus));
        }
        child->reaped = 1u;
        parent->frame->x[0] = (uint64_t)child->id;
        parent->wait_target_pid = 0;
        parent->wait_status_uaddr = 0ULL;
        parent->state = DOM_READY;
    }
}

static void linux_proc_cleanup(uint32_t tgid);

void linux_personality_try_deliver_signal_locked(ak_domain_t *dom, uint32_t cpu)
{
    if (!dom || dom->personality != AK_PERS_LINUX ||
        (dom->state != DOM_READY && dom->state != DOM_RUNNING) ||
        dom->in_signal || dom->sig_pending == 0ULL) {
        return;
    }
    for (uint32_t sig = 1u; sig < 32u; ++sig) {
        if ((dom->sig_pending & (1ULL << sig)) == 0ULL) continue;
        dom->sig_pending &= ~(1ULL << sig);
        uint64_t handler = dom->sig_handlers[sig];
        if (handler == 1ULL) {
            /* SIG_IGN */
            continue;
        }
        if (handler >= 0x1000ULL) {
            dom->sig_saved_frame = *dom->frame;
            dom->in_signal = 1u;
            dom->frame->x[0] = (uint64_t)sig;
            dom->frame->elr_el1 = handler;
            dom->frame->x[30] = dom->sig_restorers[sig];
            dom->frame->sp_el0 = (dom->frame->sp_el0 - 16ULL) & ~15ULL;
            __atomic_fetch_add(&g_linux_signals, 1ULL, __ATOMIC_RELAXED);
            return;
        }
        /* Default disposition for SIGKILL (9) / SIGTERM (15): terminate process */
        if (sig == 9u || sig == 15u) {
            dom->exit_sig = (uint8_t)sig;
            dom->exit_code = 128 + (int64_t)sig;
            dom->state = DOM_EXITED;
            int is_last = (dom->aspace && dom->aspace->refcount <= 1u);
            if (is_last) linux_proc_cleanup(dom->tgid);
            domain_reclaim_locked(dom, cpu);
            linux_notify_parent_exit_locked(dom);
            return;
        }
    }
}

static void linux_proc_cleanup(uint32_t tgid)
{
    linux_proc_t *lp = &g_lprocs[tgid];
    for (uint32_t i = 0; i < LINUX_MAX_FDS; ++i) {
        close_fd_slot(lp, i);
    }
}

ak_status_t linux_personality_register_interp(const char *path,
                                              const uint8_t *elf_bytes,
                                              size_t elf_len)
{
    if (!path || !elf_bytes || elf_len == 0u || elf_len > sizeof(g_interp_elf)) {
        return AK_EINVAL;
    }
    size_t i = 0u;
    while (path[i] && i < sizeof(g_interp_path) - 1u) {
        g_interp_path[i] = path[i];
        ++i;
    }
    g_interp_path[i] = '\0';
    for (size_t k = 0; k < elf_len; ++k) {
        g_interp_elf[k] = elf_bytes[k];
    }
    g_interp_len = elf_len;
    return AK_OK;
}

static ak_status_t build_linux_stack(ak_pagetable_t *pt,
                                     uint32_t argc,
                                     const char *const *argv,
                                     const ak_elf_loaded_t *loaded,
                                     uint64_t at_base,
                                     uint64_t *sp_out)
{
    uint64_t top_pa = 0ULL;
    for (uint32_t p = 0; p < LINUX_STACK_PAGES; ++p) {
        uint64_t pa = palloc_alloc_page();
        if (!pa) return AK_ENOMEM;
        if (mmu_map_user_page(pt, LINUX_STACK_BASE + (uint64_t)p * AK_PAGE_SIZE,
                              pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK) {
            palloc_free_page(pa);
            return AK_ENOMEM;
        }
        if (p == LINUX_STACK_PAGES - 1u) top_pa = pa;
    }

    uint64_t top_va = LINUX_STACK_BASE + (uint64_t)(LINUX_STACK_PAGES - 1u) * AK_PAGE_SIZE;
    uint8_t *stk_bytes = (uint8_t *)(uintptr_t)top_pa;

    /* 16 deterministic random bytes at top of stack for glibc AT_RANDOM stack canary */
    uint64_t rand_off = AK_PAGE_SIZE - 32ULL;
    uint64_t seed = arch_time_ns() ^ 0xA070C0DE20270010ULL;
    for (uint32_t i = 0; i < 16u; ++i) {
        seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
        stk_bytes[rand_off + i] = (uint8_t)((seed >> 32) | 1u);
    }
    uint64_t at_random_va = top_va + rand_off;

    uint64_t str_cursor = rand_off - 16ULL;
    uint64_t argv_vas[8];
    if (argc > 8u) argc = 8u;
    for (uint32_t i = 0; i < argc; ++i) {
        const char *s = argv[i] ? argv[i] : "";
        size_t alen = 0u;
        while (s[alen] && alen < 255u) ++alen;
        str_cursor -= (uint64_t)(alen + 1u);
        for (size_t k = 0; k < alen; ++k) stk_bytes[str_cursor + k] = (uint8_t)s[k];
        stk_bytes[str_cursor + alen] = 0u;
        argv_vas[i] = top_va + str_cursor;
    }

    uint64_t sp_off = (str_cursor - (uint64_t)(argc + 32u) * 8ULL) & ~15ULL;
    uint64_t *sp_words = (uint64_t *)(uintptr_t)(top_pa + sp_off);
    uint32_t w = 0u;
    sp_words[w++] = (uint64_t)argc;
    for (uint32_t i = 0; i < argc; ++i) sp_words[w++] = argv_vas[i];
    sp_words[w++] = 0ULL; /* argv NULL */
    sp_words[w++] = 0ULL; /* envp NULL */
    sp_words[w++] = AT_PHDR;   sp_words[w++] = loaded->phdr_va;
    sp_words[w++] = AT_PHENT;  sp_words[w++] = (uint64_t)loaded->phent;
    sp_words[w++] = AT_PHNUM;  sp_words[w++] = (uint64_t)loaded->phnum;
    sp_words[w++] = AT_PAGESZ; sp_words[w++] = AK_PAGE_SIZE;
    sp_words[w++] = AT_BASE;   sp_words[w++] = at_base;
    sp_words[w++] = AT_ENTRY;  sp_words[w++] = loaded->entry_va;
    sp_words[w++] = AT_UID;    sp_words[w++] = 0ULL;
    sp_words[w++] = AT_EUID;   sp_words[w++] = 0ULL;
    sp_words[w++] = AT_GID;    sp_words[w++] = 0ULL;
    sp_words[w++] = AT_EGID;   sp_words[w++] = 0ULL;
    sp_words[w++] = AT_HWCAP;  sp_words[w++] = 0ULL;
    sp_words[w++] = AT_RANDOM; sp_words[w++] = at_random_va;
    sp_words[w++] = AT_NULL;   sp_words[w++] = 0ULL;

    *sp_out = top_va + sp_off;
    return AK_OK;
}

ak_domain_t *linux_personality_spawn_elf_argv(uint32_t id,
                                              const char *name,
                                              const uint8_t *elf_bytes,
                                              size_t elf_len,
                                              uint32_t argc,
                                              const char *const *argv)
{
    if (id == 0u || id >= AK_MMU_MAX_DOMAINS || !elf_bytes || elf_len == 0u) {
        return NULL;
    }
    ak_domain_t *d = &g_domains[id];
    for (size_t i = 0; i < sizeof(*d); ++i) ((uint8_t *)d)[i] = 0u;
    d->id = id;
    d->tgid = id;
    d->cpu_affinity = AK_CPU_ANY;
    d->asid = (uint16_t)id;
    d->ring_gen = 1u;
    d->state = DOM_READY;
    d->personality = AK_PERS_LINUX;
    d->wake_deadline_ns = AK_DEADLINE_NONE;
    d->name = name;

    d->aspace = aspace_alloc(d->asid);
    if (!d->aspace) return NULL;

    ak_elf_loaded_t loaded;
    if (elf64_load_into_domain(&d->aspace->pt, elf_bytes, elf_len, &loaded) != AK_OK) {
        aspace_release(d->aspace);
        d->aspace = NULL;
        return NULL;
    }
    d->elf_segments = loaded.segments_loaded;
    d->elf_pages = loaded.pages_mapped;
    if (loaded.is_pie) {
        g_linux_pie_relocs += loaded.relocs_applied;
    }

    uint64_t initial_entry = loaded.entry_va;
    uint64_t at_base = 0ULL;
    if (loaded.has_interp) {
        if (g_interp_len == 0u || !cstr_eq(loaded.interp_path, g_interp_path)) {
            aspace_release(d->aspace);
            d->aspace = NULL;
            return NULL;
        }
        ak_elf_loaded_t interp;
        if (elf64_load_with_bias(&d->aspace->pt, g_interp_elf, g_interp_len,
                                 AK_ELF_INTERP_BIAS, &interp) != AK_OK) {
            aspace_release(d->aspace);
            d->aspace = NULL;
            return NULL;
        }
        d->elf_segments += interp.segments_loaded;
        d->elf_pages += interp.pages_mapped;
        g_linux_pie_relocs += interp.relocs_applied;
        g_linux_interp_loads += 1ULL;
        initial_entry = interp.entry_va;
        at_base = interp.load_bias;
    }

    const char *def_argv[1] = { name };
    uint64_t init_sp = 0ULL;
    if (build_linux_stack(&d->aspace->pt, argc ? argc : 1u, argc ? argv : def_argv,
                          &loaded, at_base, &init_sp) != AK_OK) {
        aspace_release(d->aspace);
        d->aspace = NULL;
        return NULL;
    }

    linux_proc_init(id);
    mmu_flush_icache_all();

    d->frame = (ak_trap_frame_t *)(void *)(d->kstack + AK_MMU_KSTACK_SIZE - sizeof(ak_trap_frame_t));
    for (size_t i = 0; i < sizeof(*d->frame); ++i) ((uint8_t *)d->frame)[i] = 0u;
    d->frame->elr_el1  = initial_entry;
    d->frame->sp_el0   = init_sp;
    d->frame->spsr_el1 = 0x0ULL;

    uart_puts("[LINUX-PERS] Spawned ELF64 ");
    uart_puts(name);
    uart_puts(loaded.has_interp ? " (ET_DYN+PT_INTERP)" : (loaded.is_pie ? " (ET_DYN PIE)" : " (ET_EXEC)"));
    uart_puts(" id="); uart_put_u64(id);
    uart_puts(" entry="); uart_put_hex64(initial_entry);
    uart_puts(" at_base="); uart_put_hex64(at_base);
    uart_puts(" relocs="); uart_put_u64(loaded.relocs_applied);
    uart_puts(" pages="); uart_put_u64(d->elf_pages);
    uart_puts(" palloc_used="); uart_put_u64(palloc_used_pages());
    uart_puts("\n");
    return d;
}

ak_domain_t *linux_personality_spawn_elf(uint32_t id,
                                         const char *name,
                                         const uint8_t *elf_bytes,
                                         size_t elf_len)
{
    return linux_personality_spawn_elf_argv(id, name, elf_bytes, elf_len, 0u, NULL);
}

void linux_personality_dispatch_syscall(ak_domain_t *dom,
                                        ak_trap_frame_t *f,
                                        int *need_resched)
{
    uint64_t nr = f->x[8];
    uint32_t cpu = arch_cpu_id();
    linux_proc_t *lp = &g_lprocs[dom->tgid];
    __atomic_fetch_add(&g_linux_syscalls, 1ULL, __ATOMIC_RELAXED);
    if (cpu == 1u) {
        __atomic_fetch_add(&g_smp_cpu1_syscalls, 1ULL, __ATOMIC_RELAXED);
    }

    switch (nr) {
    case LINUX_SYS_GETCWD: {
        uint64_t buf_va = f->x[0], sz = f->x[1];
        size_t len = 0u;
        while (lp->cwd[len]) ++len;
        if (sz < len + 1u) { f->x[0] = (uint64_t)LINUX_EINVAL; break; }
        f->x[0] = (copy_to_user(dom, buf_va, lp->cwd, len + 1u) == 0)
                      ? (uint64_t)(len + 1u)
                      : (uint64_t)LINUX_EFAULT;
        break;
    }

    case LINUX_SYS_CHDIR: {
        char raw[64], norm[AKFS_PATH_MAX];
        if (copy_cstr_from_user(dom, raw, sizeof(raw), f->x[0]) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        if (akfs_normalize_path(lp->cwd, raw, norm, sizeof(norm)) != 0) {
            f->x[0] = (uint64_t)LINUX_ENOENT;
            break;
        }
        int ino = akfs_lookup(norm);
        akfs_inode_t st;
        if (ino < 0 || akfs_stat(ino, &st) != AK_OK) {
            f->x[0] = (uint64_t)LINUX_ENOENT;
            break;
        }
        if (st.type != AKFS_TYPE_DIR) {
            f->x[0] = (uint64_t)LINUX_ENOTDIR;
            break;
        }
        for (size_t i = 0; i < AKFS_PATH_MAX; ++i) {
            lp->cwd[i] = norm[i];
            if (norm[i] == '\0') break;
        }
        f->x[0] = 0ULL;
        break;
    }

    case LINUX_SYS_UNLINKAT: {
        char raw[64], norm[AKFS_PATH_MAX];
        if (copy_cstr_from_user(dom, raw, sizeof(raw), f->x[1]) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        if (akfs_normalize_path(lp->cwd, raw, norm, sizeof(norm)) != 0) {
            f->x[0] = (uint64_t)LINUX_ENOENT;
            break;
        }
        f->x[0] = (akfs_unlink(norm) == AK_OK) ? 0ULL : (uint64_t)LINUX_ENOENT;
        break;
    }

    case LINUX_SYS_OPENAT: {
        char raw[64], norm[AKFS_PATH_MAX];
        uint64_t flags = f->x[2], mode = f->x[3];
        if (copy_cstr_from_user(dom, raw, sizeof(raw), f->x[1]) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        if (akfs_is_mounted() && akfs_normalize_path(lp->cwd, raw, norm, sizeof(norm)) == 0) {
            int ino = akfs_lookup(norm);
            if (ino < 0 && (flags & LINUX_O_CREAT)) {
                ino = akfs_create_or_trunc(norm, (uint16_t)(mode ? mode : 0644u), 1);
            } else if (ino >= 0 && (flags & LINUX_O_TRUNC)) {
                ino = akfs_create_or_trunc(norm, (uint16_t)mode, 1);
            }
            if (ino >= 0) {
                akfs_inode_t st;
                if (akfs_stat(ino, &st) == AK_OK) {
                    int fd = alloc_fd(lp, 3u);
                    if (fd < 0) { f->x[0] = (uint64_t)LINUX_EMFILE; break; }
                    lp->fds[fd].kind = (st.type == AKFS_TYPE_DIR) ? FD_AKFS_DIR : FD_AKFS_FILE;
                    lp->fds[fd].obj_idx = (uint32_t)ino;
                    lp->fds[fd].offset = (flags & LINUX_O_APPEND) ? st.size : 0u;
                    lp->fds[fd].flags = (uint32_t)flags;
                    f->x[0] = (uint64_t)fd;
                    break;
                }
            }
        }
        int found = -1;
        for (size_t i = 0; i < sizeof(g_vfs_files) / sizeof(g_vfs_files[0]); ++i) {
            if (cstr_eq(raw, g_vfs_files[i].path)) { found = (int)i; break; }
        }
        if (found < 0) { f->x[0] = (uint64_t)LINUX_ENOENT; break; }
        int fd = alloc_fd(lp, 3u);
        if (fd < 0) { f->x[0] = (uint64_t)LINUX_EMFILE; break; }
        lp->fds[fd].kind = FD_VFS_RO;
        lp->fds[fd].obj_idx = (uint32_t)found;
        lp->fds[fd].offset = 0u;
        f->x[0] = (uint64_t)fd;
        break;
    }

    case LINUX_SYS_GETDENTS64: {
        uint64_t fd = f->x[0], dirp = f->x[1], count = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind != FD_AKFS_DIR) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        akfs_inode_t dmeta;
        if (akfs_stat((int)lp->fds[fd].obj_idx, &dmeta) != AK_OK) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        uint64_t written = 0ULL;
        uint32_t cursor = lp->fds[fd].offset;
        char cname[AKFS_PATH_MAX];
        uint32_t cino = 0u;
        uint8_t ctype = 0u;
        while (akfs_next_child(dmeta.path, &cursor, cname, sizeof(cname), &cino, &ctype)) {
            size_t nlen = 0u;
            while (cname[nlen]) ++nlen;
            uint16_t reclen = (uint16_t)((19u + nlen + 1u + 7u) & ~7u);
            if (written + reclen > count) {
                cursor -= 1u;
                break;
            }
            uint8_t rec[80];
            for (size_t k = 0; k < reclen; ++k) rec[k] = 0u;
            *(uint64_t *)(void *)(rec + 0) = (uint64_t)cino;
            *(int64_t  *)(void *)(rec + 8) = (int64_t)cursor;
            *(uint16_t *)(void *)(rec + 16) = reclen;
            rec[18] = (ctype == AKFS_TYPE_DIR) ? 4u : 8u; /* DT_DIR / DT_REG */
            for (size_t k = 0; k <= nlen; ++k) rec[19u + k] = (uint8_t)cname[k];
            if (copy_to_user(dom, dirp + written, rec, reclen) != 0) {
                f->x[0] = (uint64_t)LINUX_EFAULT;
                written = ~0ULL;
                break;
            }
            written += reclen;
        }
        if (written != ~0ULL) {
            lp->fds[fd].offset = cursor;
            f->x[0] = written;
        }
        break;
    }

    case LINUX_SYS_LSEEK: {
        uint64_t fd = f->x[0];
        int64_t off = (int64_t)f->x[1];
        uint64_t whence = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind != FD_AKFS_FILE) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        akfs_inode_t st;
        if (akfs_stat((int)lp->fds[fd].obj_idx, &st) != AK_OK) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        int64_t base = (whence == 0ULL) ? 0 : ((whence == 1ULL) ? (int64_t)lp->fds[fd].offset : (int64_t)st.size);
        int64_t npos = base + off;
        if (npos < 0) { f->x[0] = (uint64_t)LINUX_EINVAL; break; }
        lp->fds[fd].offset = (uint32_t)npos;
        f->x[0] = (uint64_t)npos;
        break;
    }

    case LINUX_SYS_CLOSE: {
        uint64_t fd = f->x[0];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind == FD_NONE) {
            f->x[0] = (uint64_t)LINUX_EBADF;
        } else {
            close_fd_slot(lp, (uint32_t)fd);
            f->x[0] = 0ULL;
        }
        break;
    }

    case LINUX_SYS_PIPE2: {
        uint64_t fds_va = f->x[0];
        int pidx = -1;
        for (int i = 0; i < (int)LINUX_MAX_PIPES; ++i) {
            if (!g_pipes[i].used) { pidx = i; break; }
        }
        if (pidx < 0) { f->x[0] = (uint64_t)LINUX_EMFILE; break; }
        int rfd = alloc_fd(lp, 3u);
        if (rfd < 0) { f->x[0] = (uint64_t)LINUX_EMFILE; break; }
        lp->fds[rfd].kind = FD_PIPE_R;
        lp->fds[rfd].obj_idx = (uint32_t)pidx;
        int wfd = alloc_fd(lp, 3u);
        if (wfd < 0) { lp->fds[rfd].kind = FD_NONE; f->x[0] = (uint64_t)LINUX_EMFILE; break; }
        lp->fds[wfd].kind = FD_PIPE_W;
        lp->fds[wfd].obj_idx = (uint32_t)pidx;

        int32_t pair[2] = { rfd, wfd };
        if (copy_to_user(dom, fds_va, pair, sizeof(pair)) != 0) {
            lp->fds[rfd].kind = FD_NONE;
            lp->fds[wfd].kind = FD_NONE;
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        linux_pipe_t *p = &g_pipes[pidx];
        p->used = 1u; p->readers = 1u; p->writers = 1u; p->head = 0u; p->tail = 0u;
        g_linux_pipes_created += 1ULL;
        f->x[0] = 0ULL;
        break;
    }

    case LINUX_SYS_DUP:
    case LINUX_SYS_DUP3: {
        uint64_t oldfd = f->x[0];
        if (oldfd >= LINUX_MAX_FDS || lp->fds[oldfd].kind == FD_NONE) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        int newfd = (nr == LINUX_SYS_DUP) ? alloc_fd(lp, 3u) : (int)f->x[1];
        if (newfd < 0 || (uint32_t)newfd >= LINUX_MAX_FDS) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        if ((uint64_t)newfd == oldfd) {
            f->x[0] = (nr == LINUX_SYS_DUP3) ? (uint64_t)LINUX_EINVAL : oldfd;
            break;
        }
        close_fd_slot(lp, (uint32_t)newfd);
        lp->fds[newfd] = lp->fds[oldfd];
        if (lp->fds[newfd].kind == FD_PIPE_R) g_pipes[lp->fds[newfd].obj_idx].readers += 1u;
        if (lp->fds[newfd].kind == FD_PIPE_W) g_pipes[lp->fds[newfd].obj_idx].writers += 1u;
        f->x[0] = (uint64_t)newfd;
        break;
    }

    case LINUX_SYS_READ: {
        uint64_t fd = f->x[0], buf_va = f->x[1], count = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind == FD_NONE) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        linux_fd_t *slot = &lp->fds[fd];
        if (slot->kind == FD_AKFS_FILE) {
            uint8_t tmp[256];
            uint64_t done = 0ULL;
            int err = 0;
            while (done < count) {
                size_t chunk = (count - done > sizeof(tmp)) ? sizeof(tmp) : (size_t)(count - done);
                int64_t got = akfs_read((int)slot->obj_idx, slot->offset, tmp, chunk);
                if (got < 0) { err = 1; break; }
                if (got == 0) break;
                if (copy_to_user(dom, buf_va + done, tmp, (size_t)got) != 0) { err = 2; break; }
                slot->offset += (uint32_t)got;
                done += (uint64_t)got;
                if ((size_t)got < chunk) break;
            }
            f->x[0] = (err == 2) ? (uint64_t)LINUX_EFAULT : (err ? (uint64_t)LINUX_EINVAL : done);
        } else if (slot->kind == FD_VFS_RO) {
            const linux_vfs_entry_t *vf = &g_vfs_files[slot->obj_idx];
            uint32_t avail = (slot->offset < vf->size) ? (vf->size - slot->offset) : 0u;
            uint32_t n = (count < (uint64_t)avail) ? (uint32_t)count : avail;
            if (n > 0u && copy_to_user(dom, buf_va, vf->content + slot->offset, n) != 0) {
                f->x[0] = (uint64_t)LINUX_EFAULT;
                break;
            }
            slot->offset += n;
            f->x[0] = (uint64_t)n;
        } else if (slot->kind == FD_PIPE_R) {
            linux_pipe_t *p = &g_pipes[slot->obj_idx];
            uint32_t avail = p->tail - p->head;
            uint32_t n = (count < (uint64_t)avail) ? (uint32_t)count : avail;
            uint8_t tmp[LINUX_PIPE_BUF];
            for (uint32_t i = 0; i < n; ++i) tmp[i] = p->buf[(p->head + i) & (LINUX_PIPE_BUF - 1u)];
            if (n > 0u && copy_to_user(dom, buf_va, tmp, n) != 0) {
                f->x[0] = (uint64_t)LINUX_EFAULT;
                break;
            }
            p->head += n;
            f->x[0] = (uint64_t)n;
        } else {
            f->x[0] = (uint64_t)LINUX_EBADF;
        }
        break;
    }

    case LINUX_SYS_WRITE: {
        uint64_t fd = f->x[0], buf_va = f->x[1], count = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind == FD_NONE) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        linux_fd_t *slot = &lp->fds[fd];
        if (slot->kind == FD_CONSOLE && (fd == 1ULL || fd == 2ULL)) {
            if (count > 4096ULL) count = 4096ULL;
            uint8_t tmp[128];
            uint64_t done = 0ULL;
            int faulted = 0;
            while (done < count) {
                size_t chunk = (count - done > sizeof(tmp) - 1u) ? (sizeof(tmp) - 1u) : (size_t)(count - done);
                if (copy_from_user(dom, tmp, buf_va + done, chunk) != 0) { faulted = 1; break; }
                tmp[chunk] = '\0';
                ak_spin_lock(&g_sched_lock);
                for (size_t i = 0; i < chunk; ++i) {
                    char c = (char)tmp[i];
                    if (fd == 1ULL && g_linux_stdout_bytes < sizeof(g_linux_stdout_buf) - 1u) {
                        g_linux_stdout_buf[g_linux_stdout_bytes] = c;
                        g_linux_stdout_buf[g_linux_stdout_bytes + 1u] = '\0';
                    }
                    if (fd == 1ULL) g_linux_stdout_bytes += 1ULL;
                }
                ak_spin_unlock(&g_sched_lock);
                uart_puts((const char *)tmp);
                done += chunk;
            }
            f->x[0] = faulted ? (uint64_t)LINUX_EFAULT : done;
        } else if (slot->kind == FD_AKFS_FILE) {
            uint8_t tmp[256];
            uint64_t done = 0ULL;
            int err = 0;
            while (done < count) {
                size_t chunk = (count - done > sizeof(tmp)) ? sizeof(tmp) : (size_t)(count - done);
                if (copy_from_user(dom, tmp, buf_va + done, chunk) != 0) { err = 2; break; }
                int64_t put = akfs_write((int)slot->obj_idx, slot->offset, tmp, chunk);
                if (put < 0) { err = 1; break; }
                slot->offset += (uint32_t)put;
                done += (uint64_t)put;
                if ((size_t)put < chunk) break;
            }
            f->x[0] = (err == 2) ? (uint64_t)LINUX_EFAULT : (err ? (uint64_t)LINUX_EINVAL : done);
        } else if (slot->kind == FD_PIPE_W) {
            linux_pipe_t *p = &g_pipes[slot->obj_idx];
            uint32_t space = LINUX_PIPE_BUF - (p->tail - p->head);
            uint32_t n = (count < (uint64_t)space) ? (uint32_t)count : space;
            uint8_t tmp[LINUX_PIPE_BUF];
            if (n > 0u && copy_from_user(dom, tmp, buf_va, n) != 0) { f->x[0] = (uint64_t)LINUX_EFAULT; break; }
            for (uint32_t i = 0; i < n; ++i) p->buf[(p->tail + i) & (LINUX_PIPE_BUF - 1u)] = tmp[i];
            p->tail += n;
            f->x[0] = (uint64_t)n;
        } else {
            f->x[0] = (uint64_t)LINUX_EBADF;
        }
        break;
    }

    case LINUX_SYS_NEWFSTATAT: {
        char raw[64], norm[AKFS_PATH_MAX];
        if (copy_cstr_from_user(dom, raw, sizeof(raw), f->x[1]) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        uint8_t st[128];
        for (size_t i = 0; i < sizeof(st); ++i) st[i] = 0u;
        if (akfs_is_mounted() && akfs_normalize_path(lp->cwd, raw, norm, sizeof(norm)) == 0) {
            int ino = akfs_lookup(norm);
            akfs_inode_t meta;
            if (ino >= 0 && akfs_stat(ino, &meta) == AK_OK) {
                *(uint64_t *)(void *)(st + 8)  = (uint64_t)(ino + 1);
                *(uint32_t *)(void *)(st + 16) = (uint32_t)meta.mode;
                *(uint64_t *)(void *)(st + 48) = (uint64_t)meta.size;
                f->x[0] = (copy_to_user(dom, f->x[2], st, sizeof(st)) == 0) ? 0ULL : (uint64_t)LINUX_EFAULT;
                break;
            }
        }
        f->x[0] = (uint64_t)LINUX_ENOENT;
        break;
    }

    case LINUX_SYS_FSTAT: {
        uint64_t fd = f->x[0], st_va = f->x[1];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind == FD_NONE) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        uint8_t st[128];
        for (size_t i = 0; i < sizeof(st); ++i) st[i] = 0u;
        uint32_t mode = 0100444u;
        uint64_t sz = 0ULL;
        if (lp->fds[fd].kind == FD_AKFS_FILE || lp->fds[fd].kind == FD_AKFS_DIR) {
            akfs_inode_t meta;
            if (akfs_stat((int)lp->fds[fd].obj_idx, &meta) == AK_OK) {
                mode = (uint32_t)meta.mode;
                sz = (uint64_t)meta.size;
            }
        } else if (lp->fds[fd].kind == FD_VFS_RO) {
            sz = g_vfs_files[lp->fds[fd].obj_idx].size;
        } else if (lp->fds[fd].kind == FD_PIPE_R || lp->fds[fd].kind == FD_PIPE_W) {
            mode = 0010600u;
        } else {
            mode = 0020600u;
        }
        *(uint32_t *)(void *)(st + 16) = mode;
        *(uint64_t *)(void *)(st + 48) = sz;
        f->x[0] = (copy_to_user(dom, st_va, st, sizeof(st)) == 0) ? 0ULL : (uint64_t)LINUX_EFAULT;
        break;
    }

    case LINUX_SYS_BRK: {
        uint64_t req = f->x[0];
        if (req == 0ULL || req < LINUX_BRK_BASE || req > LINUX_BRK_LIMIT) {
            f->x[0] = lp->brk_cur;
            break;
        }
        uint64_t target_end = (req + AK_PAGE_SIZE - 1ULL) & ~(AK_PAGE_SIZE - 1ULL);
        int failed = 0;
        while (lp->brk_mapped_end < target_end) {
            uint64_t pa = palloc_alloc_page();
            if (!pa) { failed = 1; break; }
            if (mmu_map_user_page(&dom->aspace->pt, lp->brk_mapped_end, pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK) {
                palloc_free_page(pa);
                failed = 1;
                break;
            }
            lp->brk_mapped_end += AK_PAGE_SIZE;
        }
        if (!failed) {
            lp->brk_cur = req;
            __asm__ volatile("dsb ish; tlbi vmalle1is; dsb ish; isb" ::: "memory");
        }
        f->x[0] = lp->brk_cur;
        break;
    }

    case LINUX_SYS_MMAP: {
        uint64_t len = f->x[1], prot = f->x[2], flags = f->x[3];
        if (len == 0ULL || (flags & MAP_ANONYMOUS) == 0ULL) { f->x[0] = (uint64_t)LINUX_EINVAL; break; }
        if ((prot & PROT_WRITE) && (prot & PROT_EXEC)) {
            g_linux_wx_denied += 1ULL;
            f->x[0] = (uint64_t)LINUX_EPERM;
            break;
        }
        uint64_t pages = (len + AK_PAGE_SIZE - 1ULL) / AK_PAGE_SIZE;
        if (lp->mmap_next + pages * AK_PAGE_SIZE > LINUX_MMAP_LIMIT) { f->x[0] = (uint64_t)LINUX_ENOMEM; break; }
        uint32_t perm = AK_MAP_READ;
        if (prot & PROT_WRITE) perm |= AK_MAP_WRITE;
        if (prot & PROT_EXEC)  perm |= AK_MAP_EXEC;

        uint64_t base = lp->mmap_next;
        uint64_t mapped = 0ULL;
        for (; mapped < pages; ++mapped) {
            uint64_t pa = palloc_alloc_page();
            if (!pa) break;
            if (mmu_map_user_page(&dom->aspace->pt, base + mapped * AK_PAGE_SIZE, pa, perm) != AK_OK) {
                palloc_free_page(pa);
                break;
            }
        }
        if (mapped < pages) {
            for (uint64_t k = 0; k < mapped; ++k) (void)mmu_unmap_user_page(&dom->aspace->pt, base + k * AK_PAGE_SIZE);
            f->x[0] = (uint64_t)LINUX_ENOMEM;
            break;
        }
        lp->mmap_next += pages * AK_PAGE_SIZE;
        g_linux_mmap_pages += pages;
        __asm__ volatile("dsb ish; tlbi vmalle1is; dsb ish; isb" ::: "memory");
        f->x[0] = base;
        break;
    }

    case LINUX_SYS_MUNMAP: {
        uint64_t addr = f->x[0], len = f->x[1];
        if ((addr & (AK_PAGE_SIZE - 1ULL)) != 0ULL || len == 0ULL) { f->x[0] = (uint64_t)LINUX_EINVAL; break; }
        uint64_t pages = (len + AK_PAGE_SIZE - 1ULL) / AK_PAGE_SIZE;
        uint64_t unmapped = 0ULL;
        ak_spin_lock(&g_sched_lock);
        for (uint64_t i = 0; i < pages; ++i) {
            if (mmu_unmap_user_page(&dom->aspace->pt, addr + i * AK_PAGE_SIZE) == AK_OK) {
                unmapped += 1ULL;
            }
        }
        g_linux_munmap_pages += unmapped;
        ak_spin_unlock(&g_sched_lock);
        if (unmapped > 0ULL) {
            /* Broadcast Inner-Shareable TLB Shootdown across all SMP cores */
            __asm__ volatile("dsb ish; tlbi vmalle1is; dsb ish; isb" ::: "memory");
            __atomic_fetch_add(&g_smp_tlb_shootdowns, 1ULL, __ATOMIC_RELAXED);
        }
        f->x[0] = 0ULL;
        break;
    }

    case LINUX_SYS_CLONE: {
        /* AArch64 clone(flags=x0, child_stack=x1, ptid=x2, tls=x3, ctid=x4):
         *  - CLONE_VM | CLONE_THREAD: shared-address-space multi-threading
         *  - otherwise (e.g., SIGCHLD): real Copy-on-Write hardware fork()! */
        uint64_t flags = f->x[0], child_sp = f->x[1], newtls = f->x[3];
        int is_thread = ((flags & (CLONE_VM | CLONE_THREAD)) == (CLONE_VM | CLONE_THREAD));
        if (is_thread && child_sp == 0ULL) {
            f->x[0] = (uint64_t)LINUX_EINVAL;
            break;
        }
        ak_spin_lock(&g_sched_lock);
        uint32_t cid = domain_alloc_free_id_locked();
        if (cid == 0u) {
            ak_spin_unlock(&g_sched_lock);
            f->x[0] = (uint64_t)LINUX_ENOMEM;
            break;
        }

        ak_aspace_t *child_as = NULL;
        if (is_thread) {
            child_as = dom->aspace;
            aspace_retain(child_as);
        } else {
            child_as = aspace_clone_cow(dom->aspace, (uint16_t)cid);
            if (!child_as) {
                ak_spin_unlock(&g_sched_lock);
                f->x[0] = (uint64_t)LINUX_ENOMEM;
                break;
            }
        }

        ak_domain_t *child = &g_domains[cid];
        for (size_t i = 0; i < sizeof(*child); ++i) ((uint8_t *)child)[i] = 0u;
        child->id = cid;
        child->tgid = is_thread ? dom->tgid : cid;
        child->parent_id = is_thread ? dom->parent_id : dom->tgid;
        child->cpu_affinity = (g_smp_cpus_online > 1u) ? (cpu ^ 1u) : AK_CPU_ANY;
        child->asid = is_thread ? dom->asid : (uint16_t)cid;
        child->ring_gen = 1u;
        child->state = DOM_READY;
        child->personality = AK_PERS_LINUX;
        child->wake_deadline_ns = AK_DEADLINE_NONE;
        child->name = is_thread ? "linux-thread" : "linux-fork";
        child->aspace = child_as;

        if (!is_thread) {
            g_lprocs[cid] = g_lprocs[dom->tgid];
            for (uint32_t i = 0; i < LINUX_MAX_FDS; ++i) {
                if (g_lprocs[cid].fds[i].kind == FD_PIPE_R) g_pipes[g_lprocs[cid].fds[i].obj_idx].readers += 1u;
                if (g_lprocs[cid].fds[i].kind == FD_PIPE_W) g_pipes[g_lprocs[cid].fds[i].obj_idx].writers += 1u;
            }
            for (uint32_t s = 0; s < 32u; ++s) {
                child->sig_handlers[s] = dom->sig_handlers[s];
                child->sig_restorers[s] = dom->sig_restorers[s];
            }
        }

        child->frame = (ak_trap_frame_t *)(void *)(child->kstack + AK_MMU_KSTACK_SIZE - sizeof(ak_trap_frame_t));
        *child->frame = *f;
        if (child_sp != 0ULL) {
            child->frame->sp_el0 = child_sp;
        }
        child->frame->x[0] = 0ULL; /* Child returns 0 from clone/fork */
        if (flags & CLONE_SETTLS) {
            child->frame->tpidr_el0 = newtls;
        }
        /* CLONE_CHILD_SETTID (0x01000000): store child TID in child's ctid pointer */
        if ((flags & 0x01000000ULL) != 0ULL && f->x[4] != 0ULL) {
            uint32_t ctid_val = cid;
            (void)copy_to_user(child, f->x[4], &ctid_val, sizeof(ctid_val));
        }

        if (is_thread) {
            g_linux_clones += 1ULL;
        } else {
            g_linux_forks += 1ULL;
        }
        ak_spin_unlock(&g_sched_lock);

        smp_wake_peer(cpu ^ 1u);
        f->x[0] = (uint64_t)cid;
        break;
    }

    case LINUX_SYS_EXECVE: {
        char raw[64], norm[AKFS_PATH_MAX];
        if (copy_cstr_from_user(dom, raw, sizeof(raw), f->x[0]) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        if (cstr_eq(raw, "/proc/self/exe")) {
            static const char BB[] = "/bin/busybox";
            for (size_t k = 0; k < sizeof(BB); ++k) norm[k] = BB[k];
        } else if (akfs_normalize_path(lp->cwd, raw, norm, sizeof(norm)) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        /* Copy argv[] from caller address space before replacing page tables */
        char argv_buf[8][128];
        const char *argv_ptrs[8];
        uint32_t argc = 0u;
        if (f->x[1] != 0ULL) {
            for (uint32_t i = 0; i < 8u; ++i) {
                uint64_t ptr = 0ULL;
                if (copy_from_user(dom, &ptr, f->x[1] + (uint64_t)i * 8ULL, 8u) != 0 || ptr == 0ULL) {
                    break;
                }
                if (copy_cstr_from_user(dom, argv_buf[argc], sizeof(argv_buf[0]), ptr) != 0) {
                    break;
                }
                argv_ptrs[argc] = argv_buf[argc];
                argc += 1u;
            }
        }
        if (argc == 0u) {
            for (size_t k = 0; k < AKFS_PATH_MAX; ++k) {
                argv_buf[0][k] = norm[k];
                if (!norm[k]) break;
            }
            argv_ptrs[0] = argv_buf[0];
            argc = 1u;
        }

        ak_spin_lock(&g_exec_buf_lock);
        size_t elf_len = 0u;
        if (akfs_read_whole_file(norm, g_exec_elf_buf, sizeof(g_exec_elf_buf), &elf_len) != 0) {
            ak_spin_unlock(&g_exec_buf_lock);
            f->x[0] = (uint64_t)LINUX_ENOENT;
            break;
        }

        ak_aspace_t *new_as = aspace_alloc(dom->asid);
        if (!new_as) {
            ak_spin_unlock(&g_exec_buf_lock);
            f->x[0] = (uint64_t)LINUX_ENOMEM;
            break;
        }
        ak_elf_loaded_t loaded;
        if (elf64_load_into_domain(&new_as->pt, g_exec_elf_buf, elf_len, &loaded) != AK_OK) {
            aspace_release(new_as);
            ak_spin_unlock(&g_exec_buf_lock);
            f->x[0] = (uint64_t)LINUX_EINVAL;
            break;
        }
        ak_spin_unlock(&g_exec_buf_lock);

        uint64_t initial_entry = loaded.entry_va;
        uint64_t at_base = 0ULL;
        if (loaded.has_interp) {
            ak_elf_loaded_t interp;
            if (g_interp_len == 0u || !cstr_eq(loaded.interp_path, g_interp_path) ||
                elf64_load_with_bias(&new_as->pt, g_interp_elf, g_interp_len,
                                     AK_ELF_INTERP_BIAS, &interp) != AK_OK) {
                aspace_release(new_as);
                f->x[0] = (uint64_t)LINUX_ENOENT;
                break;
            }
            initial_entry = interp.entry_va;
            at_base = interp.load_bias;
        }

        uint64_t init_sp = 0ULL;
        if (build_linux_stack(&new_as->pt, argc, argv_ptrs, &loaded, at_base, &init_sp) != AK_OK) {
            aspace_release(new_as);
            f->x[0] = (uint64_t)LINUX_ENOMEM;
            break;
        }

        ak_spin_lock(&g_sched_lock);
        ak_aspace_t *old_as = dom->aspace;
        dom->aspace = new_as;
        mmu_switch_domain(&new_as->pt, dom->asid);
        mmu_flush_icache_all();
        aspace_release(old_as);

        lp->brk_cur = LINUX_BRK_BASE;
        lp->brk_mapped_end = LINUX_BRK_BASE;
        lp->mmap_next = LINUX_MMAP_BASE;
        for (uint32_t s = 0; s < 32u; ++s) {
            dom->sig_handlers[s] = 0ULL;
            dom->sig_restorers[s] = 0ULL;
        }
        dom->in_signal = 0u;
        for (size_t i = 0; i < sizeof(*f); ++i) ((uint8_t *)f)[i] = 0u;
        f->elr_el1 = initial_entry;
        f->sp_el0 = init_sp;
        f->spsr_el1 = 0x0ULL;
        g_linux_execs += 1ULL;
        ak_spin_unlock(&g_sched_lock);
        break;
    }

    case LINUX_SYS_WAIT4: {
        int32_t req_pid = (int32_t)f->x[0];
        uint64_t wstatus_va = f->x[1];
        ak_spin_lock(&g_sched_lock);
        ak_domain_t *zombie = NULL;
        int has_live_child = 0;
        for (uint32_t i = 1u; i < AK_MMU_MAX_DOMAINS; ++i) {
            ak_domain_t *d = &g_domains[i];
            if (d->state == DOM_UNUSED || d->parent_id != dom->tgid || d->reaped) continue;
            if (req_pid > 0 && (int32_t)d->id != req_pid) continue;
            if (d->state == DOM_EXITED || d->state == DOM_FAULTED) {
                zombie = d;
                break;
            }
            has_live_child = 1;
        }
        if (zombie != NULL) {
            int32_t ws = zombie->exit_sig
                             ? (int32_t)(zombie->exit_sig & 0x7fu)
                             : (int32_t)((zombie->exit_code & 0xffLL) << 8);
            zombie->reaped = 1u;
            ak_spin_unlock(&g_sched_lock);
            if (wstatus_va != 0ULL && copy_to_user(dom, wstatus_va, &ws, sizeof(ws)) != 0) {
                f->x[0] = (uint64_t)LINUX_EFAULT;
            } else {
                f->x[0] = (uint64_t)zombie->id;
            }
        } else if (has_live_child) {
            if (f->x[2] & 1ULL) { /* WNOHANG */
                ak_spin_unlock(&g_sched_lock);
                f->x[0] = 0ULL;
            } else {
                dom->wait_target_pid = req_pid;
                dom->wait_status_uaddr = wstatus_va;
                dom->state = DOM_WAIT_CHILD;
                ak_spin_unlock(&g_sched_lock);
                *need_resched = 1;
            }
        } else {
            ak_spin_unlock(&g_sched_lock);
            f->x[0] = (uint64_t)LINUX_ECHILD;
        }
        break;
    }

    case LINUX_SYS_RT_SIGACTION: {
        uint64_t sig = f->x[0], act_va = f->x[1], old_va = f->x[2];
        if (sig == 0ULL || sig >= 32ULL || sig == 9ULL || sig == 19ULL) {
            f->x[0] = (uint64_t)LINUX_EINVAL;
            break;
        }
        if (old_va != 0ULL) {
            uint64_t old_sa[4] = { dom->sig_handlers[sig], 0ULL, dom->sig_restorers[sig], 0ULL };
            if (copy_to_user(dom, old_va, old_sa, sizeof(old_sa)) != 0) {
                f->x[0] = (uint64_t)LINUX_EFAULT;
                break;
            }
        }
        if (act_va != 0ULL) {
            uint64_t new_sa[4];
            if (copy_from_user(dom, new_sa, act_va, sizeof(new_sa)) != 0) {
                f->x[0] = (uint64_t)LINUX_EFAULT;
                break;
            }
            ak_spin_lock(&g_sched_lock);
            dom->sig_handlers[sig] = new_sa[0];
            dom->sig_restorers[sig] = new_sa[2];
            ak_spin_unlock(&g_sched_lock);
        }
        f->x[0] = 0ULL;
        break;
    }

    case LINUX_SYS_RT_SIGPROCMASK:
        f->x[0] = 0ULL;
        break;

    case LINUX_SYS_KILL: {
        int32_t target_pid = (int32_t)f->x[0];
        uint64_t sig = f->x[1];
        if (target_pid <= 0 || (uint32_t)target_pid >= AK_MMU_MAX_DOMAINS || sig >= 32ULL) {
            f->x[0] = (uint64_t)LINUX_EINVAL;
            break;
        }
        ak_spin_lock(&g_sched_lock);
        ak_domain_t *tgt = &g_domains[target_pid];
        if (tgt->state == DOM_UNUSED || tgt->state == DOM_EXITED || tgt->state == DOM_FAULTED) {
            ak_spin_unlock(&g_sched_lock);
            f->x[0] = (uint64_t)LINUX_ESRCH;
            break;
        }
        if (sig > 0ULL) {
            tgt->sig_pending |= (1ULL << sig);
        }
        ak_spin_unlock(&g_sched_lock);
        smp_wake_peer(cpu ^ 1u);
        f->x[0] = 0ULL;
        break;
    }

    case LINUX_SYS_RT_SIGRETURN:
        if (!dom->in_signal) {
            f->x[0] = (uint64_t)LINUX_EINVAL;
        } else {
            *f = dom->sig_saved_frame;
            dom->in_signal = 0u;
        }
        break;

    case LINUX_SYS_FUTEX: {
        uint64_t uaddr = f->x[0];
        uint32_t op = (uint32_t)(f->x[1] & FUTEX_CMD_MASK);
        uint32_t val = (uint32_t)f->x[2];
        uint64_t pa = linux_user_va_to_pa(&dom->aspace->pt, uaddr, 0);
        if (!pa || (uaddr & 3ULL) != 0ULL) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        if (op == FUTEX_WAIT) {
            ak_spin_lock(&g_sched_lock);
            uint32_t cur = __atomic_load_n((volatile uint32_t *)(uintptr_t)pa, __ATOMIC_ACQUIRE);
            if (cur != val) {
                f->x[0] = (uint64_t)LINUX_EAGAIN;
            } else {
                dom->futex_uaddr = uaddr;
                dom->state = DOM_FUTEX_WAIT;
                f->x[0] = 0ULL;
                *need_resched = 1;
            }
            ak_spin_unlock(&g_sched_lock);
        } else if (op == FUTEX_WAKE) {
            uint32_t woken = 0u;
            ak_spin_lock(&g_sched_lock);
            for (uint32_t i = 1u; i < AK_MMU_MAX_DOMAINS && woken < val; ++i) {
                ak_domain_t *d = &g_domains[i];
                if (d->state == DOM_FUTEX_WAIT && d->aspace == dom->aspace && d->futex_uaddr == uaddr) {
                    d->futex_uaddr = 0ULL;
                    d->state = DOM_READY;
                    woken += 1u;
                }
            }
            g_linux_futex_wakes += woken;
            ak_spin_unlock(&g_sched_lock);
            if (woken > 0u) {
                smp_wake_peer(cpu ^ 1u);
            }
            f->x[0] = (uint64_t)woken;
        } else {
            f->x[0] = (uint64_t)LINUX_ENOSYS;
        }
        break;
    }

    case LINUX_SYS_EXIT:
    case LINUX_SYS_EXIT_GROUP: {
        ak_spin_lock(&g_sched_lock);
        dom->exit_code = (int64_t)f->x[0];
        dom->state = DOM_EXITED;
        uart_puts("[LINUX-PERS] cpu="); uart_put_u64(cpu);
        uart_puts(" Domain "); uart_puts(dom->name ? dom->name : "?");
        uart_puts(nr == LINUX_SYS_EXIT_GROUP ? " exit_group rc=" : " thread_exit rc=");
        uart_put_u64(f->x[0]);
        uart_puts("\n");
        int is_last = (dom->aspace && dom->aspace->refcount <= 1u);
        if (is_last) {
            linux_proc_cleanup(dom->tgid);
        }
        domain_reclaim_locked(dom, cpu);
        linux_notify_parent_exit_locked(dom);
        ak_spin_unlock(&g_sched_lock);
        smp_wake_peer(cpu ^ 1u);
        *need_resched = 1;
        break;
    }

    case LINUX_SYS_SCHED_YIELD:
        ak_spin_lock(&g_sched_lock);
        if (dom->state == DOM_RUNNING) dom->state = DOM_READY;
        ak_spin_unlock(&g_sched_lock);
        f->x[0] = 0ULL;
        *need_resched = 1;
        break;

    case LINUX_SYS_PPOLL: {
        uint64_t fds_va = f->x[0], nfds = f->x[1];
        if (nfds > 16ULL) nfds = 16ULL;
        uint64_t ready = 0ULL;
        for (uint64_t i = 0; i < nfds; ++i) {
            struct { int32_t fd; int16_t events; int16_t revents; } pfd;
            if (copy_from_user(dom, &pfd, fds_va + i * 8ULL, 8u) != 0) {
                f->x[0] = (uint64_t)LINUX_EFAULT;
                ready = ~0ULL;
                break;
            }
            pfd.revents = 0;
            if (pfd.fd >= 0 && (uint32_t)pfd.fd < LINUX_MAX_FDS) {
                linux_fd_t *s = &lp->fds[pfd.fd];
                if (s->kind == FD_SOCKET && (pfd.events & 1)) {
                    if (net_udp_readable((int)s->obj_idx)) pfd.revents |= 1;
                } else if (s->kind == FD_PIPE_R && (pfd.events & 1)) {
                    if (g_pipes[s->obj_idx].tail != g_pipes[s->obj_idx].head) pfd.revents |= 1;
                }
            }
            if (pfd.revents != 0) ready += 1ULL;
            (void)copy_to_user(dom, fds_va + i * 8ULL, &pfd, 8u);
        }
        if (ready != ~0ULL) f->x[0] = ready;
        break;
    }

    case LINUX_SYS_SOCKET: {
        uint64_t domain = f->x[0], type = f->x[1] & 0xffULL;
        if (domain != 2ULL || type != 2ULL) { /* AF_INET + SOCK_DGRAM */
            f->x[0] = (uint64_t)LINUX_EINVAL;
            break;
        }
        int sidx = net_udp_open();
        if (sidx < 0) { f->x[0] = (uint64_t)LINUX_EMFILE; break; }
        int fd = alloc_fd(lp, 3u);
        if (fd < 0) { net_udp_close(sidx); f->x[0] = (uint64_t)LINUX_EMFILE; break; }
        lp->fds[fd].kind = FD_SOCKET;
        lp->fds[fd].obj_idx = (uint32_t)sidx;
        lp->fds[fd].offset = 0u;
        f->x[0] = (uint64_t)fd;
        break;
    }

    case LINUX_SYS_BIND: {
        uint64_t fd = f->x[0], addr_va = f->x[1], addrlen = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind != FD_SOCKET || addrlen < 8ULL) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        uint8_t sa[16];
        if (copy_from_user(dom, sa, addr_va, 8u) != 0) { f->x[0] = (uint64_t)LINUX_EFAULT; break; }
        uint16_t port = (uint16_t)(((uint16_t)sa[2] << 8) | sa[3]);
        uint32_t ip   = ((uint32_t)sa[4] << 24) | ((uint32_t)sa[5] << 16) | ((uint32_t)sa[6] << 8) | sa[7];
        f->x[0] = (net_udp_bind((int)lp->fds[fd].obj_idx, ip, port) == AK_OK) ? 0ULL : (uint64_t)LINUX_EINVAL;
        break;
    }

    case LINUX_SYS_GETSOCKNAME: {
        uint64_t fd = f->x[0], addr_va = f->x[1], len_va = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind != FD_SOCKET) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        uint32_t ip = 0u; uint16_t port = 0u;
        if (net_udp_getsockname((int)lp->fds[fd].obj_idx, &ip, &port) != AK_OK) {
            f->x[0] = (uint64_t)LINUX_EINVAL;
            break;
        }
        uint8_t sa[16];
        for (size_t i = 0; i < 16u; ++i) sa[i] = 0u;
        sa[0] = 2u; sa[1] = 0u; /* AF_INET LE */
        sa[2] = (uint8_t)(port >> 8); sa[3] = (uint8_t)(port & 0xffu);
        sa[4] = (uint8_t)(ip >> 24); sa[5] = (uint8_t)((ip >> 16) & 0xffu);
        sa[6] = (uint8_t)((ip >> 8) & 0xffu); sa[7] = (uint8_t)(ip & 0xffu);
        uint32_t out_len = 16u;
        if (copy_to_user(dom, addr_va, sa, 16u) != 0 ||
            (len_va != 0ULL && copy_to_user(dom, len_va, &out_len, 4u) != 0)) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
        } else {
            f->x[0] = 0ULL;
        }
        break;
    }

    case LINUX_SYS_SENDTO: {
        uint64_t fd = f->x[0], buf_va = f->x[1], len = f->x[2], addr_va = f->x[4], addrlen = f->x[5];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind != FD_SOCKET || addrlen < 8ULL) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        if (len > AK_NET_DGRAM_MAX) len = AK_NET_DGRAM_MAX;
        uint8_t sa[16], tmp[AK_NET_DGRAM_MAX];
        if (copy_from_user(dom, sa, addr_va, 8u) != 0 ||
            (len > 0u && copy_from_user(dom, tmp, buf_va, (size_t)len) != 0)) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        uint16_t dport = (uint16_t)(((uint16_t)sa[2] << 8) | sa[3]);
        uint32_t dip   = ((uint32_t)sa[4] << 24) | ((uint32_t)sa[5] << 16) | ((uint32_t)sa[6] << 8) | sa[7];
        ak_status_t rc = net_udp_sendto((int)lp->fds[fd].obj_idx, dip, dport, tmp, (size_t)len);
        f->x[0] = (rc == AK_OK) ? len : (uint64_t)LINUX_EAGAIN;
        break;
    }

    case LINUX_SYS_RECVFROM: {
        uint64_t fd = f->x[0], buf_va = f->x[1], len = f->x[2], addr_va = f->x[4], len_va = f->x[5];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind != FD_SOCKET) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        if (len > AK_NET_DGRAM_MAX) len = AK_NET_DGRAM_MAX;
        uint8_t tmp[AK_NET_DGRAM_MAX];
        size_t got = 0u;
        uint32_t sip = 0u; uint16_t sport = 0u;
        ak_status_t rc = net_udp_recvfrom((int)lp->fds[fd].obj_idx, tmp, (size_t)len, &got, &sip, &sport);
        if (rc == AK_EAGAIN) { f->x[0] = (uint64_t)LINUX_EAGAIN; break; }
        if (rc != AK_OK) { f->x[0] = (uint64_t)LINUX_EINVAL; break; }
        if (got > 0u && copy_to_user(dom, buf_va, tmp, got) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        if (addr_va != 0ULL) {
            uint8_t sa[16];
            for (size_t i = 0; i < 16u; ++i) sa[i] = 0u;
            sa[0] = 2u; sa[1] = 0u;
            sa[2] = (uint8_t)(sport >> 8); sa[3] = (uint8_t)(sport & 0xffu);
            sa[4] = (uint8_t)(sip >> 24); sa[5] = (uint8_t)((sip >> 16) & 0xffu);
            sa[6] = (uint8_t)((sip >> 8) & 0xffu); sa[7] = (uint8_t)(sip & 0xffu);
            (void)copy_to_user(dom, addr_va, sa, 16u);
            uint32_t slen = 16u;
            if (len_va != 0ULL) (void)copy_to_user(dom, len_va, &slen, 4u);
        }
        f->x[0] = (uint64_t)got;
        break;
    }

    case LINUX_SYS_FCNTL: {
        uint64_t fd = f->x[0], cmd = f->x[1], arg = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind == FD_NONE) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        if (cmd == 0ULL || cmd == 1030ULL) { /* F_DUPFD / F_DUPFD_CLOEXEC */
            uint32_t min_fd = (arg < LINUX_MAX_FDS) ? (uint32_t)arg : LINUX_MAX_FDS;
            int nfd = alloc_fd(lp, min_fd);
            if (nfd < 0) { f->x[0] = (uint64_t)LINUX_EMFILE; break; }
            lp->fds[nfd] = lp->fds[fd];
            if (lp->fds[nfd].kind == FD_PIPE_R) g_pipes[lp->fds[nfd].obj_idx].readers += 1u;
            if (lp->fds[nfd].kind == FD_PIPE_W) g_pipes[lp->fds[nfd].obj_idx].writers += 1u;
            f->x[0] = (uint64_t)nfd;
        } else if (cmd == 1ULL || cmd == 2ULL || cmd == 4ULL) {
            f->x[0] = 0ULL;
        } else if (cmd == 3ULL) {
            f->x[0] = (uint64_t)lp->fds[fd].flags;
        } else {
            f->x[0] = 0ULL;
        }
        break;
    }

    case LINUX_SYS_IOCTL: {
        uint64_t req = f->x[1], arg = f->x[2];
        if (req == 0x5413ULL && arg != 0ULL) { /* TIOCGWINSZ */
            uint16_t ws[4] = { 24u, 80u, 0u, 0u };
            f->x[0] = (copy_to_user(dom, arg, ws, sizeof(ws)) == 0) ? 0ULL : (uint64_t)LINUX_EFAULT;
        } else {
            f->x[0] = (uint64_t)LINUX_ENOTTY;
        }
        break;
    }

    case LINUX_SYS_WRITEV: {
        uint64_t fd = f->x[0], iov_va = f->x[1], iovcnt = f->x[2];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind == FD_NONE) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        if (iovcnt > 16ULL) iovcnt = 16ULL;
        uint64_t total = 0ULL;
        for (uint64_t i = 0; i < iovcnt; ++i) {
            uint64_t iov[2];
            if (copy_from_user(dom, iov, iov_va + i * 16ULL, 16u) != 0) { total = (uint64_t)LINUX_EFAULT; break; }
            if (iov[1] == 0ULL) continue;
            ak_trap_frame_t sub = *f;
            sub.x[0] = fd; sub.x[1] = iov[0]; sub.x[2] = iov[1]; sub.x[8] = LINUX_SYS_WRITE;
            int dummy = 0;
            linux_personality_dispatch_syscall(dom, &sub, &dummy);
            if ((int64_t)sub.x[0] < 0) { total = sub.x[0]; break; }
            total += sub.x[0];
        }
        f->x[0] = total;
        break;
    }

    case LINUX_SYS_SENDFILE: {
        uint64_t out_fd = f->x[0], in_fd = f->x[1], count = f->x[3];
        if (out_fd >= LINUX_MAX_FDS || in_fd >= LINUX_MAX_FDS ||
            lp->fds[out_fd].kind == FD_NONE || lp->fds[in_fd].kind != FD_AKFS_FILE) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        if (count > 4096ULL) count = 4096ULL;
        uint8_t tmp[256];
        uint64_t total = 0ULL;
        while (total < count) {
            size_t chunk = (count - total > sizeof(tmp) - 1u) ? (sizeof(tmp) - 1u) : (size_t)(count - total);
            int64_t got = akfs_read((int)lp->fds[in_fd].obj_idx, lp->fds[in_fd].offset, tmp, chunk);
            if (got <= 0) break;
            lp->fds[in_fd].offset += (uint32_t)got;
            if (lp->fds[out_fd].kind == FD_CONSOLE) {
                tmp[got] = '\0';
                ak_spin_lock(&g_sched_lock);
                for (int64_t k = 0; k < got; ++k) {
                    if (out_fd == 1ULL && g_linux_stdout_bytes < sizeof(g_linux_stdout_buf) - 1u) {
                        g_linux_stdout_buf[g_linux_stdout_bytes] = (char)tmp[k];
                        g_linux_stdout_buf[g_linux_stdout_bytes + 1u] = '\0';
                    }
                    if (out_fd == 1ULL) g_linux_stdout_bytes += 1ULL;
                }
                ak_spin_unlock(&g_sched_lock);
                uart_puts((const char *)tmp);
            } else if (lp->fds[out_fd].kind == FD_AKFS_FILE) {
                int64_t put = akfs_write((int)lp->fds[out_fd].obj_idx, lp->fds[out_fd].offset, tmp, (size_t)got);
                if (put > 0) lp->fds[out_fd].offset += (uint32_t)put;
            }
            total += (uint64_t)got;
        }
        f->x[0] = total;
        break;
    }

    case LINUX_SYS_READLINKAT: {
        char raw[64];
        if (copy_cstr_from_user(dom, raw, sizeof(raw), f->x[1]) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        if (cstr_eq(raw, "/proc/self/exe")) {
            static const char EXE[] = "/bin/busybox";
            size_t len = sizeof(EXE) - 1u;
            if (len > f->x[3]) len = (size_t)f->x[3];
            f->x[0] = (copy_to_user(dom, f->x[2], EXE, len) == 0) ? (uint64_t)len : (uint64_t)LINUX_EFAULT;
        } else {
            f->x[0] = (uint64_t)LINUX_ENOENT;
        }
        break;
    }

    case LINUX_SYS_UNAME: {
        uint8_t uts[390];
        for (size_t i = 0; i < sizeof(uts); ++i) uts[i] = 0u;
        static const char *const F[6] = {
            "AutoKernel", "autokernel-m1", "1.0.0-m1", "#1 SMP ARM64", "aarch64", "(none)"
        };
        for (int i = 0; i < 6; ++i) {
            for (size_t k = 0; F[i][k] && k < 64u; ++k) uts[i * 65 + k] = (uint8_t)F[i][k];
        }
        f->x[0] = (copy_to_user(dom, f->x[0], uts, sizeof(uts)) == 0) ? 0ULL : (uint64_t)LINUX_EFAULT;
        break;
    }

    case LINUX_SYS_MPROTECT:
        if ((f->x[2] & PROT_WRITE) && (f->x[2] & PROT_EXEC)) {
            g_linux_wx_denied += 1ULL;
            f->x[0] = (uint64_t)LINUX_EPERM;
        } else {
            f->x[0] = 0ULL;
        }
        break;

    case LINUX_SYS_PRLIMIT64:
        if (f->x[3] != 0ULL) {
            uint64_t lim[2] = { 8ULL * 1024ULL * 1024ULL, ~0ULL };
            f->x[0] = (copy_to_user(dom, f->x[3], lim, sizeof(lim)) == 0) ? 0ULL : (uint64_t)LINUX_EFAULT;
        } else {
            f->x[0] = 0ULL;
        }
        break;

    case LINUX_SYS_GETRANDOM: {
        uint64_t buf_va = f->x[0], len = f->x[1];
        if (len > 256ULL) len = 256ULL;
        uint8_t rnd[256];
        uint64_t seed = arch_time_ns() ^ 0x5A17C0DE12345678ULL;
        for (uint64_t i = 0; i < len; ++i) {
            seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
            rnd[i] = (uint8_t)(seed >> 32);
        }
        f->x[0] = (copy_to_user(dom, buf_va, rnd, (size_t)len) == 0) ? len : (uint64_t)LINUX_EFAULT;
        break;
    }

    case LINUX_SYS_SET_ROBUST_LIST:
    case LINUX_SYS_PRCTL:
    case LINUX_SYS_SETGID:
    case LINUX_SYS_SETUID:
    case LINUX_SYS_GETUID:
    case LINUX_SYS_GETEUID:
    case LINUX_SYS_GETGID:
    case LINUX_SYS_GETEGID:
        f->x[0] = 0ULL;
        break;

    case LINUX_SYS_RSEQ:
        f->x[0] = (uint64_t)LINUX_ENOSYS;
        break;

    case LINUX_SYS_GETPID:
        f->x[0] = (uint64_t)dom->tgid;
        break;

    case LINUX_SYS_GETPPID:
        f->x[0] = (uint64_t)dom->parent_id;
        break;

    case LINUX_SYS_GETTID:
    case LINUX_SYS_SET_TID_ADDRESS:
        f->x[0] = (uint64_t)dom->id;
        break;

    case LINUX_SYS_CLOCK_GETTIME: {
        ak_ns_t ns = arch_time_ns();
        uint64_t ts[2] = { ns / 1000000000ULL, ns % 1000000000ULL };
        f->x[0] = (copy_to_user(dom, f->x[1], ts, sizeof(ts)) == 0) ? 0ULL : (uint64_t)LINUX_EFAULT;
        break;
    }

    default:
        f->x[0] = (uint64_t)LINUX_ENOSYS;
        break;
    }
}

#endif /* CONFIG_LINUX_PERSONALITY */
