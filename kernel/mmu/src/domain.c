/* AutoKernel MMU: Protection Domain Lifecycle, Isolation & Fault Containment. */
#include "domain.h"
#include "uart.h"

ak_domain_t    g_domains[AK_MMU_MAX_DOMAINS];
ak_domain_t   *g_current_domain = NULL;
ak_hook_slot_t g_ipc_hook;
ak_hook_slot_t g_idle_hook;
volatile uint64_t g_ctx_switches = 0ULL;
volatile uint64_t g_faults_contained = 0ULL;
volatile uint64_t g_syscalls_handled = 0ULL;

static void mem_zero(void *dst, size_t n)
{
    uint8_t *p = (uint8_t *)dst;
    for (size_t i = 0; i < n; ++i) {
        p[i] = 0u;
    }
}

static void mem_copy(void *dst, const void *src, size_t n)
{
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    for (size_t i = 0; i < n; ++i) {
        d[i] = s[i];
    }
}

void domain_init_all(void)
{
    mem_zero(g_domains, sizeof(g_domains));
    mem_zero(&g_ipc_hook, sizeof(g_ipc_hook));
    mem_zero(&g_idle_hook, sizeof(g_idle_hook));
    g_current_domain = NULL;
}

ak_domain_t *domain_spawn(uint32_t id,
                          const char *name,
                          const void *code_src,
                          size_t code_len,
                          int map_secret_page,
                          uint64_t secret_magic)
{
    if (id == 0u || id >= AK_MMU_MAX_DOMAINS || code_len > AK_PAGE_SIZE) {
        return NULL;
    }
    ak_domain_t *d = &g_domains[id];
    mem_zero(d, sizeof(*d));
    d->id = id;
    d->asid = (uint16_t)id;
    d->ring_gen = 1u;
    d->state = DOM_READY;
    d->wake_deadline_ns = AK_DEADLINE_NONE;
    d->name = name;

    /* Copy EL0 user payload into isolated code frame */
    mem_copy(d->code_page, code_src, code_len);

    /* Stamp per-domain private data & optional secret page */
    *(uint64_t *)(void *)d->data_page = 0xD0000000ULL | id;
    if (map_secret_page) {
        *(uint64_t *)(void *)d->secret_page = secret_magic;
    }

    /* Build isolated per-domain ARMv8-A page tables */
    mmu_init_domain_table(&d->pt,
                          (uint64_t)(uintptr_t)d->code_page,
                          (uint64_t)(uintptr_t)d->stack_page,
                          (uint64_t)(uintptr_t)d->data_page,
                          map_secret_page ? (uint64_t)(uintptr_t)d->secret_page : 0ULL);

    /* Initialize shared kernel/core Completion Ring */
    (void)ak_cring_init(&d->cring, d->cring_storage, AK_MMU_RING_CAP);

    /* Place initial EL0 TrapFrame at top of domain's 4 KiB kernel stack */
    d->frame = (ak_trap_frame_t *)(void *)(d->kstack + AK_MMU_KSTACK_SIZE - sizeof(ak_trap_frame_t));
    mem_zero(d->frame, sizeof(*d->frame));
    d->frame->elr_el1 = AK_USER_CODE_VA;
    d->frame->sp_el0 = AK_USER_STACK_VA + AK_PAGE_SIZE - 16ULL;
    d->frame->spsr_el1 = 0x0ULL; /* EL0t, DAIF unmasked (IRQs enabled in EL0!) */
    d->frame->x[0] = (uint64_t)id;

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

void domain_kill_on_fault(ak_domain_t *dom, uint64_t esr, uint64_t far)
{
    if (!dom) {
        return;
    }
    dom->state = DOM_FAULTED;
    dom->fault_esr = esr;
    dom->fault_far = far;
    dom->exit_code = (int64_t)AK_EFAULT;
    /* Revoke all outstanding capability handles to this domain's Completion Ring! */
    dom->ring_gen = (uint16_t)(dom->ring_gen + 1u);
    if (dom->ring_gen == 0u) {
        dom->ring_gen = 1u;
    }
    g_faults_contained += 1u;

    uart_puts("[MMU-TRAP] Domain ");
    uart_puts(dom->name ? dom->name : "?");
    uart_puts(" (id=");
    uart_put_u64(dom->id);
    uart_puts(") KILLED on hardware EL0 fault: ESR=");
    uart_put_hex64(esr);
    uart_puts(" EC=");
    uart_put_hex64((esr >> 26) & 0x3fu);
    uart_puts(" FAR=");
    uart_put_hex64(far);
    uart_puts(" -> capability revoked, kernel & siblings intact!\n");
}

void domain_wake_sleepers(ak_ns_t now_ns)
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

ak_ns_t domain_earliest_deadline(ak_ns_t now_ns)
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

ak_domain_t *domain_pick_next(void)
{
    uint32_t start = g_current_domain ? g_current_domain->id : 0u;
    for (uint32_t step = 1u; step <= AK_MMU_MAX_DOMAINS; ++step) {
        uint32_t idx = (start + step) % AK_MMU_MAX_DOMAINS;
        if (idx == 0u) {
            continue;
        }
        if (g_domains[idx].state == DOM_READY) {
            return &g_domains[idx];
        }
    }
    return NULL;
}
