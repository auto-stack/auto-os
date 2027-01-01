/* AutoKernel MMU: Protection Domain, TrapFrame, CSpace, and Shared Core Completion Ring. */
#ifndef AUTOKERNEL_MMU_DOMAIN_H
#define AUTOKERNEL_MMU_DOMAIN_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"
#include "autokernel/ak_time.h"
#include "autokernel/ak_ring.h"
#include "autokernel/ak_hook.h"
#include "mmu.h"

#define AK_MMU_MAX_DOMAINS   4u
#define AK_MMU_CSPACE_SLOTS  8u
#define AK_MMU_RING_CAP      16u
#define AK_MMU_KSTACK_SIZE   4096u

/* Exact 288-byte trap frame matching arch/aarch64/boot.S SAVE_TRAP_FRAME. */
typedef struct {
    uint64_t x[31];
    uint64_t sp_el0;
    uint64_t elr_el1;
    uint64_t spsr_el1;
    uint64_t tpidr_el0;
    uint64_t reserved;
} ak_trap_frame_t;

_Static_assert(sizeof(ak_trap_frame_t) == 288, "ak_trap_frame_t must match boot.S");

typedef enum {
    DOM_UNUSED   = 0,
    DOM_READY    = 1,
    DOM_SLEEPING = 2,
    DOM_EXITED   = 3,
    DOM_FAULTED  = 4
} ak_dom_state_t;

typedef struct {
    uint32_t       id;
    uint16_t       asid;
    uint16_t       ring_gen;
    ak_dom_state_t state;
    int64_t        exit_code;
    uint64_t       fault_esr;
    uint64_t       fault_far;
    ak_ns_t        wake_deadline_ns;
    const char    *name;

    /* Per-domain isolated page tables & physical 4 KiB frames */
    ak_pagetable_t pt;
    uint8_t        code_page[AK_PAGE_SIZE]   __attribute__((aligned(4096)));
    uint8_t        stack_page[AK_PAGE_SIZE]  __attribute__((aligned(4096)));
    uint8_t        data_page[AK_PAGE_SIZE]   __attribute__((aligned(4096)));
    uint8_t        secret_page[AK_PAGE_SIZE] __attribute__((aligned(4096)));

    /* Per-domain kernel exception stack (TrapFrame resides at top: kstack + 4096 - 288) */
    uint8_t        kstack[AK_MMU_KSTACK_SIZE] __attribute__((aligned(16)));
    ak_trap_frame_t *frame;

    /* Capability Space & shared kernel/core Completion Ring */
    ak_cap_t       cspace[AK_MMU_CSPACE_SLOTS];
    ak_cqe_t       cring_storage[AK_MMU_RING_CAP];
    ak_cring_t     cring;
} ak_domain_t;

extern ak_domain_t    g_domains[AK_MMU_MAX_DOMAINS];
extern ak_domain_t   *g_current_domain;
extern ak_hook_slot_t g_ipc_hook;
extern ak_hook_slot_t g_idle_hook;
extern volatile uint64_t g_ctx_switches;
extern volatile uint64_t g_faults_contained;
extern volatile uint64_t g_syscalls_handled;

void         domain_init_all(void);
ak_domain_t *domain_spawn(uint32_t id,
                          const char *name,
                          const void *code_src,
                          size_t code_len,
                          int map_secret_page,
                          uint64_t secret_magic);
ak_cap_t     domain_mint_ring_cap(ak_domain_t *target, uint16_t rights);
void         domain_kill_on_fault(ak_domain_t *dom, uint64_t esr, uint64_t far);
ak_domain_t *domain_pick_next(void);
void         domain_wake_sleepers(ak_ns_t now_ns);
ak_ns_t      domain_earliest_deadline(ak_ns_t now_ns);

extern _Noreturn void ak_enter_frame(ak_trap_frame_t *frame);

#endif /* AUTOKERNEL_MMU_DOMAIN_H */
