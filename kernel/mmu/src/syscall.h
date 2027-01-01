/* AutoKernel MMU Unified SVC #0 Syscall Numbers (Phase 2: +Upcall +Disk Witness). */
#ifndef AUTOKERNEL_MMU_SYSCALL_H
#define AUTOKERNEL_MMU_SYSCALL_H

#include <stdint.h>

enum {
    AK_SYS_LOG              = 1,  /* x0=tag, x1=val0, x2=val1 -> 0 */
    AK_SYS_TIME_NS          = 2,  /* () -> monotonic ns */
    AK_SYS_SLEEP_NS         = 3,  /* x0=delta_ns -> AK_OK or AK_EPERM */
    AK_SYS_IPC_SEND         = 4,  /* x0=cspace_idx, x1=payload0, x2=payload1 -> ak_status_t */
    AK_SYS_RING_POLL        = 5,  /* () -> x0=status, x1=source_id, x2=value0, x3=value1 */
    AK_SYS_YIELD            = 6,  /* () -> 0 */
    AK_SYS_EXIT             = 7,  /* x0=exit_code -> does not return */
    AK_SYS_REGISTER_UPCALL  = 8,  /* x0=entry_va, x1=upcall_stack_top -> AK_OK */
    AK_SYS_UPCALL_RETURN    = 9,  /* () -> restores saved EL0 context */
    AK_SYS_DISK_WITNESS     = 10, /* x0=disk_cspace_idx, x1=gt_switches, x2=upcall_val -> AK_OK/AK_EPERM */
    AK_SYS_FB_PRESENT       = 11, /* x0=gpu_cspace_idx, x1=bg_rgb, x2=card_rgb -> AK_OK/AK_EPERM/AK_EINVAL */
    AK_SYS_INPUT_POLL       = 12  /* x0=inp_cspace_idx -> x0=status, x1=type, x2=code, x3=value */
};

#endif /* AUTOKERNEL_MMU_SYSCALL_H */
