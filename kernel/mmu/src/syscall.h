/* AutoKernel MMU Unified SVC #0 Syscall Numbers (shared by EL1 & EL0). */
#ifndef AUTOKERNEL_MMU_SYSCALL_H
#define AUTOKERNEL_MMU_SYSCALL_H

#include <stdint.h>

enum {
    AK_SYS_LOG       = 1, /* x0=tag, x1=val0, x2=val1 -> 0 */
    AK_SYS_TIME_NS   = 2, /* () -> monotonic ns */
    AK_SYS_SLEEP_NS  = 3, /* x0=delta_ns -> AK_OK or AK_EPERM (denied by AK_HOOK_IDLE_ENTER) */
    AK_SYS_IPC_SEND  = 4, /* x0=cspace_idx, x1=payload0, x2=payload1 -> ak_status_t */
    AK_SYS_RING_POLL = 5, /* () -> x0=status, x1=source_id, x2=value0, x3=value1 */
    AK_SYS_YIELD     = 6, /* () -> 0 */
    AK_SYS_EXIT      = 7  /* x0=exit_code -> does not return */
};

#endif /* AUTOKERNEL_MMU_SYSCALL_H */
