/* AutoKernel MMU: Pluggable Linux AArch64 Personality (AK-04 + AK-05 + AK-06).
 * Implements ET_DYN PIE, mmap/munmap (W^X), brk, per-process FD table, pipe2,
 * dup/dup3, openat/fstat/read/write/close, clone(CLONE_VM|CLONE_THREAD|CLONE_SETTLS),
 * per-thread TPIDR_EL0 TLS, futex(WAIT/WAKE), getpid/gettid, clock_gettime, exit/exit_group. */
#include "linux_personality.h"

#if CONFIG_LINUX_PERSONALITY

#include "elf64.h"
#include "palloc.h"
#include "gicv3.h"
#include "uart.h"

/* Linux AArch64 syscall numbers (asm-generic/unistd.h) */
#define LINUX_SYS_DUP             23ULL
#define LINUX_SYS_DUP3            24ULL
#define LINUX_SYS_OPENAT          56ULL
#define LINUX_SYS_CLOSE           57ULL
#define LINUX_SYS_PIPE2           59ULL
#define LINUX_SYS_READ            63ULL
#define LINUX_SYS_WRITE           64ULL
#define LINUX_SYS_FSTAT           80ULL
#define LINUX_SYS_EXIT            93ULL
#define LINUX_SYS_EXIT_GROUP      94ULL
#define LINUX_SYS_SET_TID_ADDRESS 96ULL
#define LINUX_SYS_FUTEX           98ULL
#define LINUX_SYS_CLOCK_GETTIME   113ULL
#define LINUX_SYS_GETPID          172ULL
#define LINUX_SYS_GETTID          178ULL
#define LINUX_SYS_BRK             214ULL
#define LINUX_SYS_MUNMAP          215ULL
#define LINUX_SYS_CLONE           220ULL
#define LINUX_SYS_MMAP            222ULL

/* Linux errno (negated) */
#define LINUX_EPERM   (-1LL)
#define LINUX_ENOENT  (-2LL)
#define LINUX_EBADF   (-9LL)
#define LINUX_EAGAIN  (-11LL)
#define LINUX_ENOMEM  (-12LL)
#define LINUX_EFAULT  (-14LL)
#define LINUX_EINVAL  (-22LL)
#define LINUX_EMFILE  (-24LL)
#define LINUX_ENOSYS  (-38LL)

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

#define LINUX_MAX_FDS     16u
#define LINUX_MAX_PIPES   4u
#define LINUX_PIPE_BUF    256u
#define LINUX_BRK_BASE    0x00A00000ULL
#define LINUX_BRK_LIMIT   0x00E00000ULL
#define LINUX_MMAP_BASE   0x14000000ULL
#define LINUX_MMAP_LIMIT  0x1C000000ULL

typedef enum {
    FD_NONE    = 0,
    FD_CONSOLE = 1,
    FD_PIPE_R  = 2,
    FD_PIPE_W  = 3,
    FD_VFS_RO  = 4
} linux_fd_kind_t;

typedef struct {
    linux_fd_kind_t kind;
    uint32_t        obj_idx;
    uint32_t        offset;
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
    linux_fd_t fds[LINUX_MAX_FDS];
} linux_proc_t;

typedef struct {
    const char *path;
    const char *content;
    uint32_t    size;
} linux_vfs_entry_t;

static const char VFS_RELEASE_TEXT[] = "AutoKernel-MMU 0.7 (aarch64; linux-personality; smp; pt-interp)\n";

static const linux_vfs_entry_t g_vfs_files[] = {
    { "/etc/autokernel-release", VFS_RELEASE_TEXT, sizeof(VFS_RELEASE_TEXT) - 1u },
};

static linux_proc_t g_lprocs[AK_MMU_MAX_DOMAINS];
static linux_pipe_t g_pipes[LINUX_MAX_PIPES];
static char         g_interp_path[48];
static uint8_t      g_interp_elf[16384] __attribute__((aligned(4096)));
static size_t       g_interp_len = 0u;

volatile uint64_t g_linux_syscalls = 0ULL;
volatile uint64_t g_linux_stdout_bytes = 0ULL;
volatile uint64_t g_linux_mmap_pages = 0ULL;
volatile uint64_t g_linux_munmap_pages = 0ULL;
volatile uint64_t g_linux_wx_denied = 0ULL;
volatile uint64_t g_linux_pipes_created = 0ULL;
volatile uint64_t g_linux_pie_relocs = 0ULL;
volatile uint64_t g_linux_interp_loads = 0ULL;
volatile uint64_t g_linux_clones = 0ULL;
volatile uint64_t g_linux_futex_wakes = 0ULL;
char g_linux_stdout_buf[256];

static uint64_t linux_user_va_to_pa(const ak_pagetable_t *pt, uint64_t va, int require_write)
{
    if (!pt || !pt->l1_pa) return 0ULL;
    uint64_t l1_idx = (va >> 30) & 0x1ffULL;
    uint64_t l2_idx = (va >> 21) & 0x1ffULL;
    uint64_t l3_idx = (va >> 12) & 0x1ffULL;
    if (l1_idx != 0ULL || (l2_idx >= 64ULL && l2_idx < 96ULL)) return 0ULL;
    const uint64_t *l1 = (const uint64_t *)(uintptr_t)pt->l1_pa;
    if ((l1[0] & 0x3ULL) != 0x3ULL) return 0ULL;
    const uint64_t *l2 = (const uint64_t *)(uintptr_t)(l1[0] & 0x0000FFFFFFFFF000ULL);
    if ((l2[l2_idx] & 0x3ULL) != 0x3ULL) return 0ULL;
    const uint64_t *l3 = (const uint64_t *)(uintptr_t)(l2[l2_idx] & 0x0000FFFFFFFFF000ULL);
    uint64_t pte = l3[l3_idx];
    uint64_t ap = (pte >> 6) & 0x3ULL;
    if ((pte & 0x3ULL) != 0x3ULL) return 0ULL;
    if (require_write) {
        if (ap != 1ULL) return 0ULL;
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
    lp->fds[0].kind = FD_CONSOLE;
    lp->fds[1].kind = FD_CONSOLE;
    lp->fds[2].kind = FD_CONSOLE;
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

ak_domain_t *linux_personality_spawn_elf(uint32_t id,
                                         const char *name,
                                         const uint8_t *elf_bytes,
                                         size_t elf_len)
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

    uint64_t stk_pa = palloc_alloc_page();
    if (!stk_pa) {
        aspace_release(d->aspace);
        d->aspace = NULL;
        return NULL;
    }
    if (mmu_map_user_page(&d->aspace->pt, AK_USER_STACK_VA, stk_pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK) {
        palloc_free_page(stk_pa);
        aspace_release(d->aspace);
        d->aspace = NULL;
        return NULL;
    }

    uint64_t str_off = AK_PAGE_SIZE - 64ULL;
    uint8_t *stk_bytes = (uint8_t *)(uintptr_t)stk_pa;
    size_t nlen = 0u;
    while (name[nlen] && nlen < 48u) {
        stk_bytes[str_off + nlen] = (uint8_t)name[nlen];
        ++nlen;
    }
    stk_bytes[str_off + nlen] = 0u;
    uint64_t argv0_va = AK_USER_STACK_VA + str_off;

    /* Standard Linux AArch64 initial stack: argc, argv, NULL, envp=NULL, full ELF auxv[] */
    uint64_t sp_off = str_off - 160ULL; /* 16-byte aligned, 20 uint64_t slots */
    uint64_t *sp_words = (uint64_t *)(uintptr_t)(stk_pa + sp_off);
    uint32_t w = 0u;
    sp_words[w++] = 1ULL;          /* argc */
    sp_words[w++] = argv0_va;      /* argv[0] */
    sp_words[w++] = 0ULL;          /* argv[1] = NULL */
    sp_words[w++] = 0ULL;          /* envp[0] = NULL */
    sp_words[w++] = AT_PHDR;   sp_words[w++] = loaded.phdr_va;
    sp_words[w++] = AT_PHENT;  sp_words[w++] = (uint64_t)loaded.phent;
    sp_words[w++] = AT_PHNUM;  sp_words[w++] = (uint64_t)loaded.phnum;
    sp_words[w++] = AT_PAGESZ; sp_words[w++] = AK_PAGE_SIZE;
    sp_words[w++] = AT_BASE;   sp_words[w++] = at_base;
    sp_words[w++] = AT_ENTRY;  sp_words[w++] = loaded.entry_va;
    sp_words[w++] = AT_NULL;   sp_words[w++] = 0ULL;

    linux_proc_init(id);
    mmu_flush_icache_all();

    d->frame = (ak_trap_frame_t *)(void *)(d->kstack + AK_MMU_KSTACK_SIZE - sizeof(ak_trap_frame_t));
    for (size_t i = 0; i < sizeof(*d->frame); ++i) ((uint8_t *)d->frame)[i] = 0u;
    d->frame->elr_el1  = initial_entry;
    d->frame->sp_el0   = AK_USER_STACK_VA + sp_off;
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
    case LINUX_SYS_OPENAT: {
        char path[64];
        if (copy_cstr_from_user(dom, path, sizeof(path), f->x[1]) != 0) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
            break;
        }
        int found = -1;
        for (size_t i = 0; i < sizeof(g_vfs_files) / sizeof(g_vfs_files[0]); ++i) {
            if (cstr_eq(path, g_vfs_files[i].path)) { found = (int)i; break; }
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
        if (slot->kind == FD_VFS_RO) {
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

    case LINUX_SYS_FSTAT: {
        uint64_t fd = f->x[0], st_va = f->x[1];
        if (fd >= LINUX_MAX_FDS || lp->fds[fd].kind == FD_NONE) { f->x[0] = (uint64_t)LINUX_EBADF; break; }
        uint8_t st[128];
        for (size_t i = 0; i < sizeof(st); ++i) st[i] = 0u;
        uint32_t mode = 0100444u;
        uint64_t sz = 0ULL;
        if (lp->fds[fd].kind == FD_VFS_RO) sz = g_vfs_files[lp->fds[fd].obj_idx].size;
        else if (lp->fds[fd].kind == FD_PIPE_R || lp->fds[fd].kind == FD_PIPE_W) mode = 0010600u;
        else mode = 0020600u;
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
        /* AArch64 clone(flags=x0, child_stack=x1, ptid=x2, tls=x3, ctid=x4) */
        uint64_t flags = f->x[0], child_sp = f->x[1], newtls = f->x[3];
        if ((flags & (CLONE_VM | CLONE_THREAD)) != (CLONE_VM | CLONE_THREAD) || child_sp == 0ULL) {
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

        ak_domain_t *child = &g_domains[cid];
        for (size_t i = 0; i < sizeof(*child); ++i) ((uint8_t *)child)[i] = 0u;
        child->id = cid;
        child->tgid = dom->tgid;
        /* Place cloned child on peer core (CPU 1) to run truly in parallel with parent! */
        child->cpu_affinity = (g_smp_cpus_online > 1u) ? (cpu ^ 1u) : AK_CPU_ANY;
        child->asid = dom->asid;
        child->ring_gen = 1u;
        child->state = DOM_READY;
        child->personality = AK_PERS_LINUX;
        child->wake_deadline_ns = AK_DEADLINE_NONE;
        child->name = "linux-thread";
        child->aspace = dom->aspace;
        aspace_retain(child->aspace);

        child->frame = (ak_trap_frame_t *)(void *)(child->kstack + AK_MMU_KSTACK_SIZE - sizeof(ak_trap_frame_t));
        *child->frame = *f;
        child->frame->sp_el0 = child_sp;
        child->frame->x[0] = 0ULL; /* Child returns 0 from clone */
        if (flags & CLONE_SETTLS) {
            child->frame->tpidr_el0 = newtls;
        }

        g_linux_clones += 1ULL;
        ak_spin_unlock(&g_sched_lock);

        /* Send real GICv3 SGI 0 IPI to wake CPU 1 to execute cloned child thread! */
        smp_wake_peer(cpu ^ 1u);
        f->x[0] = (uint64_t)cid; /* Parent receives child TID */
        break;
    }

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
        ak_spin_unlock(&g_sched_lock);
        smp_wake_peer(cpu ^ 1u);
        *need_resched = 1;
        break;
    }

    case LINUX_SYS_GETPID:
        f->x[0] = (uint64_t)dom->tgid;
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
