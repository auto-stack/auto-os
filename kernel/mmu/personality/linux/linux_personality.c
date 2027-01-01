/* AutoKernel MMU: Pluggable Linux AArch64 Personality Implementation. */
#include "linux_personality.h"

#if CONFIG_LINUX_PERSONALITY

#include "elf64.h"
#include "palloc.h"
#include "gicv3.h"
#include "uart.h"

/* Linux AArch64 syscall numbers (asm-generic/unistd.h) */
#define LINUX_SYS_WRITE           64ULL
#define LINUX_SYS_EXIT            93ULL
#define LINUX_SYS_EXIT_GROUP      94ULL
#define LINUX_SYS_SET_TID_ADDRESS 96ULL
#define LINUX_SYS_CLOCK_GETTIME   113ULL
#define LINUX_SYS_GETPID          172ULL
#define LINUX_SYS_BRK             214ULL

/* Linux errno (negated) */
#define LINUX_EBADF   (-9LL)
#define LINUX_EFAULT  (-14LL)
#define LINUX_EINVAL  (-22LL)
#define LINUX_ENOSYS  (-38LL)

/* Linux auxv keys */
#define AT_NULL   0ULL
#define AT_PAGESZ 6ULL

volatile uint64_t g_linux_syscalls = 0ULL;
volatile uint64_t g_linux_stdout_bytes = 0ULL;
char g_linux_stdout_buf[128];

/* Translate user VA through domain's own page table (enforcing user-mapped check!). */
static uint64_t linux_user_va_to_pa(const ak_pagetable_t *pt, uint64_t va)
{
    if (!pt || !pt->l1_pa) {
        return 0ULL;
    }
    uint64_t l1_idx = (va >> 30) & 0x1ffULL;
    uint64_t l2_idx = (va >> 21) & 0x1ffULL;
    uint64_t l3_idx = (va >> 12) & 0x1ffULL;
    if (l1_idx != 0ULL || (l2_idx >= 64ULL && l2_idx < 96ULL)) {
        return 0ULL;
    }
    const uint64_t *l1 = (const uint64_t *)(uintptr_t)pt->l1_pa;
    if ((l1[0] & 0x3ULL) != 0x3ULL) {
        return 0ULL;
    }
    const uint64_t *l2 = (const uint64_t *)(uintptr_t)(l1[0] & 0x0000FFFFFFFFF000ULL);
    if ((l2[l2_idx] & 0x3ULL) != 0x3ULL) {
        return 0ULL;
    }
    const uint64_t *l3 = (const uint64_t *)(uintptr_t)(l2[l2_idx] & 0x0000FFFFFFFFF000ULL);
    uint64_t pte = l3[l3_idx];
    /* Must be valid page descriptor with AP[1] == 1 (EL0 accessible) */
    if ((pte & 0x3ULL) != 0x3ULL || (pte & (1ULL << 6)) == 0ULL) {
        return 0ULL;
    }
    return (pte & 0x0000FFFFFFFFF000ULL) | (va & 0xfffULL);
}

static int copy_from_user(const ak_domain_t *dom, void *dst, uint64_t user_va, size_t len)
{
    uint8_t *out = (uint8_t *)dst;
    for (size_t i = 0; i < len; ++i) {
        uint64_t pa = linux_user_va_to_pa(&dom->pt, user_va + i);
        if (pa == 0ULL) {
            return -1;
        }
        out[i] = *(const uint8_t *)(uintptr_t)pa;
    }
    return 0;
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
    for (size_t i = 0; i < sizeof(*d); ++i) {
        ((uint8_t *)d)[i] = 0u;
    }
    d->id = id;
    d->asid = (uint16_t)id;
    d->ring_gen = 1u;
    d->state = DOM_READY;
    d->personality = AK_PERS_LINUX;
    d->wake_deadline_ns = AK_DEADLINE_NONE;
    d->name = name;

    if (mmu_create_domain_table(&d->pt) != AK_OK) {
        return NULL;
    }

    ak_elf_loaded_t loaded;
    if (elf64_load_into_domain(&d->pt, elf_bytes, elf_len, &loaded) != AK_OK) {
        mmu_destroy_domain_table(&d->pt);
        return NULL;
    }
    d->elf_segments = loaded.segments_loaded;
    d->elf_pages = loaded.pages_mapped;

    /* Allocate 4 KiB EL0 stack and populate standard Linux AArch64 ABI startup stack:
     *   [sp+0]  argc = 1
     *   [sp+8]  argv[0] -> "/bin/hello-ac.elf"
     *   [sp+16] NULL (argv terminator)
     *   [sp+24] NULL (envp terminator)
     *   [sp+32] AT_PAGESZ (6), 4096
     *   [sp+48] AT_NULL (0), 0
     */
    uint64_t stk_pa = palloc_alloc_page();
    if (!stk_pa) {
        mmu_destroy_domain_table(&d->pt);
        return NULL;
    }
    if (mmu_map_user_page(&d->pt, AK_USER_STACK_VA, stk_pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK) {
        palloc_free_page(stk_pa);
        mmu_destroy_domain_table(&d->pt);
        return NULL;
    }

    /* Place argv[0] string near top of stack page */
    static const char ARGV0[] = "/bin/hello-ac.elf";
    uint64_t str_off = AK_PAGE_SIZE - 64ULL;
    uint8_t *stk_bytes = (uint8_t *)(uintptr_t)stk_pa;
    for (size_t i = 0; i < sizeof(ARGV0); ++i) {
        stk_bytes[str_off + i] = (uint8_t)ARGV0[i];
    }
    uint64_t argv0_va = AK_USER_STACK_VA + str_off;

    /* 16-byte aligned SP right below argv0 string (8 uint64_t words = 64 bytes) */
    uint64_t sp_off = str_off - 64ULL;
    uint64_t *sp_words = (uint64_t *)(uintptr_t)(stk_pa + sp_off);
    sp_words[0] = 1ULL;        /* argc */
    sp_words[1] = argv0_va;    /* argv[0] */
    sp_words[2] = 0ULL;        /* argv[1] = NULL */
    sp_words[3] = 0ULL;        /* envp[0] = NULL */
    sp_words[4] = AT_PAGESZ;   /* auxv[0].a_type */
    sp_words[5] = AK_PAGE_SIZE;/* auxv[0].a_val = 4096 */
    sp_words[6] = AT_NULL;     /* auxv[1].a_type */
    sp_words[7] = 0ULL;        /* auxv[1].a_val */

    mmu_flush_icache_all();

    d->frame = (ak_trap_frame_t *)(void *)(d->kstack + AK_MMU_KSTACK_SIZE - sizeof(ak_trap_frame_t));
    for (size_t i = 0; i < sizeof(*d->frame); ++i) {
        ((uint8_t *)d->frame)[i] = 0u;
    }
    d->frame->elr_el1  = loaded.entry_va;
    d->frame->sp_el0   = AK_USER_STACK_VA + sp_off;
    d->frame->spsr_el1 = 0x0ULL; /* EL0t */

    uart_puts("[LINUX-PERS] Spawned ELF64 ");
    uart_puts(name);
    uart_puts(" id="); uart_put_u64(id);
    uart_puts(" entry="); uart_put_hex64(loaded.entry_va);
    uart_puts(" segs="); uart_put_u64(loaded.segments_loaded);
    uart_puts(" pages="); uart_put_u64(loaded.pages_mapped);
    uart_puts(" palloc_used="); uart_put_u64(palloc_used_pages());
    uart_puts("\n");
    return d;
}

void linux_personality_dispatch_syscall(ak_domain_t *dom,
                                        ak_trap_frame_t *f,
                                        int *need_resched)
{
    uint64_t nr = f->x[8];
    g_linux_syscalls += 1ULL;

    switch (nr) {
    case LINUX_SYS_WRITE: {
        uint64_t fd = f->x[0];
        uint64_t buf_va = f->x[1];
        uint64_t count = f->x[2];
        if (fd != 1ULL && fd != 2ULL) {
            f->x[0] = (uint64_t)LINUX_EBADF;
            break;
        }
        if (count > 4096ULL) {
            count = 4096ULL;
        }
        uint8_t tmp[128];
        uint64_t done = 0ULL;
        int faulted = 0;
        while (done < count) {
            size_t chunk = (count - done > sizeof(tmp)) ? sizeof(tmp) : (size_t)(count - done);
            if (copy_from_user(dom, tmp, buf_va + done, chunk) != 0) {
                faulted = 1;
                break;
            }
            for (size_t i = 0; i < chunk; ++i) {
                char c = (char)tmp[i];
                if (fd == 1ULL && g_linux_stdout_bytes < sizeof(g_linux_stdout_buf) - 1u) {
                    g_linux_stdout_buf[g_linux_stdout_bytes] = c;
                    g_linux_stdout_buf[g_linux_stdout_bytes + 1u] = '\0';
                }
                if (fd == 1ULL) {
                    g_linux_stdout_bytes += 1ULL;
                }
                if (c == '\n') {
                    uart_putc('\r');
                }
                uart_putc(c);
            }
            done += chunk;
        }
        f->x[0] = faulted ? (uint64_t)LINUX_EFAULT : done;
        break;
    }

    case LINUX_SYS_EXIT:
    case LINUX_SYS_EXIT_GROUP:
        dom->exit_code = (int64_t)f->x[0];
        dom->state = DOM_EXITED;
        uart_puts("[LINUX-PERS] Domain ");
        uart_puts(dom->name ? dom->name : "?");
        uart_puts(" exit_group rc=");
        uart_put_u64(f->x[0]);
        uart_puts("\n");
        domain_reclaim(dom);
        *need_resched = 1;
        break;

    case LINUX_SYS_GETPID:
        f->x[0] = (uint64_t)dom->id;
        break;

    case LINUX_SYS_SET_TID_ADDRESS:
        f->x[0] = (uint64_t)dom->id;
        break;

    case LINUX_SYS_CLOCK_GETTIME: {
        ak_ns_t ns = arch_time_ns();
        uint64_t ts_va = f->x[1];
        uint64_t sec_pa = linux_user_va_to_pa(&dom->pt, ts_va);
        uint64_t nsec_pa = linux_user_va_to_pa(&dom->pt, ts_va + 8ULL);
        if (!sec_pa || !nsec_pa) {
            f->x[0] = (uint64_t)LINUX_EFAULT;
        } else {
            *(uint64_t *)(uintptr_t)sec_pa = ns / 1000000000ULL;
            *(uint64_t *)(uintptr_t)nsec_pa = ns % 1000000000ULL;
            f->x[0] = 0ULL;
        }
        break;
    }

    case LINUX_SYS_BRK:
        /* Minimal static brk query returns fixed heap ceiling */
        f->x[0] = 0x00300000ULL;
        break;

    default:
        f->x[0] = (uint64_t)LINUX_ENOSYS;
        break;
    }
}

#endif /* CONFIG_LINUX_PERSONALITY */
