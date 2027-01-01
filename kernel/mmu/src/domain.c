/* AutoKernel MMU: SMP-Safe Refcounted Address Space, ELF64 Domain Lifecycle & Upcall. */
#include "domain.h"
#include "elf64.h"
#include "palloc.h"
#include "uart.h"

ak_domain_t    g_domains[AK_MMU_MAX_DOMAINS];
ak_domain_t   *g_cpu_current[AK_MAX_CPUS];
ak_spinlock_t  g_sched_lock = { 0u };
ak_hook_slot_t g_ipc_hook;
ak_hook_slot_t g_idle_hook;
volatile uint64_t g_ctx_switches = 0ULL;
volatile uint64_t g_faults_contained = 0ULL;
volatile uint64_t g_syscalls_handled = 0ULL;
volatile uint64_t g_upcalls_total = 0ULL;
volatile uint64_t g_green_switches_reported = 0ULL;

static ak_aspace_t g_aspaces[AK_MMU_MAX_ASPACES];
static uint32_t    g_rr_cursor[AK_MAX_CPUS];

static void mem_zero(void *dst, size_t n)
{
    uint8_t *p = (uint8_t *)dst;
    for (size_t i = 0; i < n; ++i) p[i] = 0u;
}

void domain_init_all(void)
{
    mem_zero(g_domains, sizeof(g_domains));
    mem_zero(g_aspaces, sizeof(g_aspaces));
    mem_zero(g_cpu_current, sizeof(g_cpu_current));
    mem_zero(g_rr_cursor, sizeof(g_rr_cursor));
    mem_zero(&g_ipc_hook, sizeof(g_ipc_hook));
    mem_zero(&g_idle_hook, sizeof(g_idle_hook));
    g_sched_lock.locked = 0u;
}

ak_aspace_t *aspace_alloc(uint16_t asid)
{
    for (uint32_t i = 0; i < AK_MMU_MAX_ASPACES; ++i) {
        if (!g_aspaces[i].used) {
            mem_zero(&g_aspaces[i], sizeof(g_aspaces[i]));
            if (mmu_create_domain_table(&g_aspaces[i].pt) != AK_OK) {
                return NULL;
            }
            g_aspaces[i].asid = asid;
            g_aspaces[i].refcount = 1u;
            g_aspaces[i].used = 1u;
            return &g_aspaces[i];
        }
    }
    return NULL;
}

ak_aspace_t *aspace_clone_cow(ak_aspace_t *src, uint16_t asid)
{
    if (!src || !src->used) return NULL;
    for (uint32_t i = 0; i < AK_MMU_MAX_ASPACES; ++i) {
        if (!g_aspaces[i].used) {
            mem_zero(&g_aspaces[i], sizeof(g_aspaces[i]));
            if (mmu_clone_cow_table(&src->pt, &g_aspaces[i].pt) != AK_OK) {
                return NULL;
            }
            g_aspaces[i].asid = asid;
            g_aspaces[i].refcount = 1u;
            g_aspaces[i].used = 1u;
            return &g_aspaces[i];
        }
    }
    return NULL;
}

void aspace_retain(ak_aspace_t *as)
{
    if (as && as->used) {
        as->refcount += 1u;
    }
}

void aspace_release(ak_aspace_t *as)
{
    if (!as || !as->used || as->refcount == 0u) {
        return;
    }
    as->refcount -= 1u;
    if (as->refcount == 0u) {
        mmu_destroy_domain_table(&as->pt);
        as->used = 0u;
    }
}

uint32_t domain_alloc_free_id_locked(void)
{
    for (uint32_t i = 1u; i < AK_MMU_MAX_DOMAINS; ++i) {
        if (g_domains[i].state == DOM_UNUSED) {
            return i;
        }
    }
    return 0u;
}

ak_domain_t *domain_spawn_elf(uint32_t id,
                              const char *name,
                              const uint8_t *elf_bytes,
                              size_t elf_len,
                              int map_secret_page,
                              uint64_t secret_magic)
{
    if (id == 0u || id >= AK_MMU_MAX_DOMAINS || !elf_bytes || elf_len == 0u) {
        return NULL;
    }
    ak_domain_t *d = &g_domains[id];
    mem_zero(d, sizeof(*d));
    d->id = id;
    d->tgid = id;
    d->cpu_affinity = AK_CPU_ANY;
    d->asid = (uint16_t)id;
    d->ring_gen = 1u;
    d->state = DOM_READY;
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

    uint64_t stk_pa = palloc_alloc_page();
    uint64_t ustk_pa = palloc_alloc_page();
    uint64_t data_pa = palloc_alloc_page();
    if (!stk_pa || !ustk_pa || !data_pa) {
        if (stk_pa) palloc_free_page(stk_pa);
        if (ustk_pa) palloc_free_page(ustk_pa);
        if (data_pa) palloc_free_page(data_pa);
        aspace_release(d->aspace);
        return NULL;
    }
    *(uint64_t *)(uintptr_t)data_pa = 0xD0000000ULL | id;

    if (mmu_map_user_page(&d->aspace->pt, AK_USER_STACK_VA, stk_pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK ||
        mmu_map_user_page(&d->aspace->pt, AK_USER_UPCALL_STK_VA, ustk_pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK ||
        mmu_map_user_page(&d->aspace->pt, AK_USER_DATA_VA, data_pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK) {
        aspace_release(d->aspace);
        return NULL;
    }

    if (map_secret_page) {
        uint64_t sec_pa = palloc_alloc_page();
        if (!sec_pa) {
            aspace_release(d->aspace);
            return NULL;
        }
        *(uint64_t *)(uintptr_t)sec_pa = secret_magic;
        if (mmu_map_user_page(&d->aspace->pt, AK_USER_SECRET_VA, sec_pa, AK_MAP_READ | AK_MAP_WRITE) != AK_OK) {
            palloc_free_page(sec_pa);
            aspace_release(d->aspace);
            return NULL;
        }
    }

    mmu_flush_icache_all();
    (void)ak_cring_init(&d->cring, d->cring_storage, AK_MMU_RING_CAP);

    d->frame = (ak_trap_frame_t *)(void *)(d->kstack + AK_MMU_KSTACK_SIZE - sizeof(ak_trap_frame_t));
    mem_zero(d->frame, sizeof(*d->frame));
    d->frame->elr_el1 = loaded.entry_va;
    d->frame->sp_el0 = AK_USER_STACK_VA + AK_PAGE_SIZE - 16ULL;
    d->frame->spsr_el1 = 0x0ULL;
    d->frame->x[0] = (uint64_t)id;

    uart_puts("[ELF64-SPAWN] Domain ");
    uart_puts(name);
    uart_puts(" id="); uart_put_u64(id);
    uart_puts(" entry="); uart_put_hex64(loaded.entry_va);
    uart_puts(" segs="); uart_put_u64(loaded.segments_loaded);
    uart_puts(" pages="); uart_put_u64(loaded.pages_mapped);
    uart_puts(" palloc_used="); uart_put_u64(palloc_used_pages());
    uart_puts("\n");
    return d;
}

ak_cap_t domain_mint_ring_cap(ak_domain_t *target, uint16_t rights)
{
    if (!target || target->state == DOM_UNUSED) {
        return AK_CAP_NULL;
    }
    return ak_cap_make((uint16_t)target->id, target->ring_gen, AK_OBJ_RING,
                       (uint8_t)target->id, rights);
}

ak_cap_t domain_mint_disk_cap(uint16_t sector, uint16_t rights)
{
    return ak_cap_make(sector, 1u, AK_OBJ_VMO, 0u, rights);
}

void domain_reclaim_locked(ak_domain_t *dom, uint32_t cpu)
{
    if (!dom || dom->reclaimed) {
        return;
    }
    if (cpu < AK_MAX_CPUS && g_cpu_current[cpu] == dom) {
        mmu_switch_to_kernel_base();
        g_cpu_current[cpu] = NULL;
    }
    uint64_t before = palloc_used_pages();
    aspace_release(dom->aspace);
    dom->aspace = NULL;
    uint64_t after = palloc_used_pages();
    dom->reclaimed = 1u;

    dom->ring_gen = (uint16_t)(dom->ring_gen + 1u);
    if (dom->ring_gen == 0u) dom->ring_gen = 1u;

    uart_puts("[MMU-RECLAIM] cpu="); uart_put_u64(cpu);
    uart_puts(" Domain "); uart_puts(dom->name ? dom->name : "?");
    uart_puts(" freed_pages="); uart_put_u64(before - after);
    uart_puts(" palloc_used="); uart_put_u64(after);
    uart_puts("\n");
}

void domain_kill_on_fault(ak_domain_t *dom, uint64_t esr, uint64_t far)
{
    if (!dom) return;
    uint32_t cpu = arch_cpu_id();
    ak_spin_lock(&g_sched_lock);
    dom->state = DOM_FAULTED;
    dom->fault_esr = esr;
    dom->fault_far = far;
    dom->exit_code = (int64_t)AK_EFAULT;
    __atomic_fetch_add(&g_faults_contained, 1u, __ATOMIC_RELAXED);

    uart_puts("[MMU-TRAP] cpu="); uart_put_u64(cpu);
    uart_puts(" Domain "); uart_puts(dom->name ? dom->name : "?");
    uart_puts(" (id="); uart_put_u64(dom->id);
    uart_puts(") KILLED on hardware EL0 fault: ESR="); uart_put_hex64(esr);
    uart_puts(" EC="); uart_put_hex64((esr >> 26) & 0x3fu);
    uart_puts(" FAR="); uart_put_hex64(far);
    uart_puts(" -> reclaiming frames & revoking cap!\n");

    domain_reclaim_locked(dom, cpu);
    ak_spin_unlock(&g_sched_lock);
    smp_wake_peer(cpu ^ 1u);
}

void domain_try_deliver_upcall_locked(ak_domain_t *dom)
{
    if (!dom || (dom->state != DOM_READY && dom->state != DOM_RUNNING) ||
        dom->in_upcall || dom->upcall_entry_va == 0ULL) {
        return;
    }
    if (ak_cring_is_empty(&dom->cring)) return;
    ak_cqe_t cqe;
    if (ak_cring_pop(&dom->cring, &cqe) != AK_OK) return;

    dom->saved_frame = *dom->frame;
    dom->in_upcall = 1u;
    dom->upcalls_delivered += 1u;
    __atomic_fetch_add(&g_upcalls_total, 1u, __ATOMIC_RELAXED);

    mem_zero(dom->frame, sizeof(*dom->frame));
    dom->frame->elr_el1  = dom->upcall_entry_va;
    dom->frame->sp_el0   = dom->upcall_stack_top;
    dom->frame->spsr_el1 = 0x0ULL;
    dom->frame->x[0]     = (uint64_t)cqe.source_id;
    dom->frame->x[1]     = cqe.value0;
    dom->frame->x[2]     = cqe.value1;
    dom->frame->x[3]     = (uint64_t)(int64_t)cqe.status;
}

void domain_wake_sleepers_locked(ak_ns_t now_ns)
{
    for (uint32_t i = 1u; i < AK_MMU_MAX_DOMAINS; ++i) {
        ak_domain_t *d = &g_domains[i];
        if (d->state == DOM_SLEEPING && d->wake_deadline_ns != AK_DEADLINE_NONE &&
            ak_ns_reached(now_ns, d->wake_deadline_ns)) {
            d->wake_deadline_ns = AK_DEADLINE_NONE;
            d->state = DOM_READY;
        }
    }
}

ak_ns_t domain_earliest_deadline_locked(ak_ns_t now_ns)
{
    ak_ns_t earliest = AK_DEADLINE_NONE;
    for (uint32_t i = 1u; i < AK_MMU_MAX_DOMAINS; ++i) {
        ak_domain_t *d = &g_domains[i];
        if (d->state == DOM_SLEEPING && d->wake_deadline_ns != AK_DEADLINE_NONE) {
            ak_ns_t rem = ak_ns_remaining(now_ns, d->wake_deadline_ns);
            earliest = ak_deadline_min(earliest, rem);
        }
    }
    return earliest;
}

int domain_any_active_locked(void)
{
    for (uint32_t i = 1u; i < AK_MMU_MAX_DOMAINS; ++i) {
        ak_dom_state_t st = g_domains[i].state;
        if (st == DOM_READY || st == DOM_RUNNING ||
            st == DOM_SLEEPING || st == DOM_FUTEX_WAIT ||
            st == DOM_WAIT_CHILD) {
            return 1;
        }
    }
    return 0;
}

ak_domain_t *domain_pick_next_for_cpu_locked(uint32_t cpu)
{
    uint32_t start = g_rr_cursor[cpu];
    for (uint32_t step = 1u; step <= AK_MMU_MAX_DOMAINS; ++step) {
        uint32_t idx = (start + step) % AK_MMU_MAX_DOMAINS;
        if (idx == 0u) continue;
        ak_domain_t *d = &g_domains[idx];
        if (d->state != DOM_READY) continue;
        /* Respect CPU affinity when SMP has >= 2 cores; fall back to CPU 0 on single-core */
        if (g_smp_cpus_online > 1u && d->cpu_affinity != AK_CPU_ANY && d->cpu_affinity != cpu) {
            continue;
        }
        d->state = DOM_RUNNING;
        d->last_cpu = cpu;
        g_rr_cursor[cpu] = idx;
        return d;
    }
    return NULL;
}
