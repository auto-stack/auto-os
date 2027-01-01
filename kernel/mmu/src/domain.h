/* AutoKernel MMU: SMP-Safe Protection Domain, Refcounted Address Space, Upcall & Futex. */
#ifndef AUTOKERNEL_MMU_DOMAIN_H
#define AUTOKERNEL_MMU_DOMAIN_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"
#include "autokernel/ak_time.h"
#include "autokernel/ak_ring.h"
#include "autokernel/ak_hook.h"
#include "mmu.h"
#include "smp.h"

#define AK_MMU_MAX_DOMAINS   16u
#define AK_MMU_MAX_ASPACES   16u
#define AK_MMU_CSPACE_SLOTS  8u
#define AK_MMU_RING_CAP      16u
#define AK_MMU_KSTACK_SIZE   4096u
#define AK_CPU_ANY           0xffffffffu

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
    DOM_UNUSED     = 0,
    DOM_READY      = 1,
    DOM_RUNNING    = 2,
    DOM_SLEEPING   = 3,
    DOM_FUTEX_WAIT = 4,
    DOM_WAIT_CHILD = 5,
    DOM_EXITED     = 6,
    DOM_FAULTED    = 7
} ak_dom_state_t;

enum {
    AK_PERS_NATIVE = 0,
    AK_PERS_LINUX  = 1
};

/* Refcounted address space shared by CLONE_VM threads (freed only when refcount -> 0). */
typedef struct {
    ak_pagetable_t pt;
    uint32_t       refcount;
    uint16_t       asid;
    uint8_t        used;
} ak_aspace_t;

typedef struct {
    uint32_t       id;
    uint32_t       tgid;        /* Thread group ID (owner process id for CLONE_THREAD) */
    uint32_t       parent_id;   /* Parent process id (for fork/wait4) */
    uint32_t       cpu_affinity;/* AK_CPU_ANY or pinned CPU index (0 / 1) */
    uint32_t       last_cpu;    /* Last CPU that executed this domain */
    uint16_t       asid;
    uint16_t       ring_gen;
    ak_dom_state_t state;
    uint8_t        personality;
    uint8_t        reaped;
    uint8_t        exit_sig;
    int64_t        exit_code;
    uint64_t       fault_esr;
    uint64_t       fault_far;
    ak_ns_t        wake_deadline_ns;
    uint64_t       futex_uaddr; /* VA blocked on FUTEX_WAIT */
    int32_t        wait_target_pid;
    uint64_t       wait_status_uaddr;
    const char    *name;

    /* POSIX signal delivery state */
    uint64_t        sig_pending;
    uint64_t        sig_handlers[32];
    uint64_t        sig_restorers[32];
    uint8_t         in_signal;
    ak_trap_frame_t sig_saved_frame;

    /* Refcounted shared address space */
    ak_aspace_t   *aspace;
    uint32_t       elf_segments;
    uint32_t       elf_pages;
    uint8_t        reclaimed;

    /* User-space Green-Thread Upcall activation state */
    uint64_t        upcall_entry_va;
    uint64_t        upcall_stack_top;
    uint8_t         in_upcall;
    uint32_t        upcalls_delivered;
    ak_trap_frame_t saved_frame;

    /* Per-domain kernel exception stack (TrapFrame at top: kstack + 4096 - 288) */
    uint8_t        kstack[AK_MMU_KSTACK_SIZE] __attribute__((aligned(16)));
    ak_trap_frame_t *frame;

    /* Capability Space & shared kernel/core Completion Ring */
    ak_cap_t       cspace[AK_MMU_CSPACE_SLOTS];
    ak_cqe_t       cring_storage[AK_MMU_RING_CAP];
    ak_cring_t     cring;
} ak_domain_t;

extern ak_domain_t    g_domains[AK_MMU_MAX_DOMAINS];
extern ak_domain_t   *g_cpu_current[AK_MAX_CPUS];
extern ak_spinlock_t  g_sched_lock;
extern ak_hook_slot_t g_ipc_hook;
extern ak_hook_slot_t g_idle_hook;
extern volatile uint64_t g_ctx_switches;
extern volatile uint64_t g_faults_contained;
extern volatile uint64_t g_syscalls_handled;
extern volatile uint64_t g_upcalls_total;
extern volatile uint64_t g_green_switches_reported;

void         domain_init_all(void);
ak_aspace_t *aspace_alloc(uint16_t asid);
ak_aspace_t *aspace_clone_cow(ak_aspace_t *src, uint16_t asid);
void         aspace_retain(ak_aspace_t *as);
void         aspace_release(ak_aspace_t *as);
uint32_t     domain_alloc_free_id_locked(void);

ak_domain_t *domain_spawn_elf(uint32_t id,
                              const char *name,
                              const uint8_t *elf_bytes,
                              size_t elf_len,
                              int map_secret_page,
                              uint64_t secret_magic);
ak_cap_t     domain_mint_ring_cap(ak_domain_t *target, uint16_t rights);
ak_cap_t     domain_mint_disk_cap(uint16_t sector, uint16_t rights);
void         domain_reclaim_locked(ak_domain_t *dom, uint32_t cpu);
void         domain_kill_on_fault(ak_domain_t *dom, uint64_t esr, uint64_t far);
void         domain_try_deliver_upcall_locked(ak_domain_t *dom);
ak_domain_t *domain_pick_next_for_cpu_locked(uint32_t cpu);
int          domain_any_active_locked(void);
void         domain_wake_sleepers_locked(ak_ns_t now_ns);
ak_ns_t      domain_earliest_deadline_locked(ak_ns_t now_ns);

extern _Noreturn void ak_enter_frame(ak_trap_frame_t *frame);

#endif /* AUTOKERNEL_MMU_DOMAIN_H */
