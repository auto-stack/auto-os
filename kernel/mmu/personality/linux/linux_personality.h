/* AutoKernel MMU: Pluggable Linux / POSIX Personality (compile-time optional!).
 *
 * When CONFIG_LINUX_PERSONALITY=1:
 *  - Builds standard Linux AArch64 initial EL0 stack (argc, argv, envp, auxv w/ AT_PAGESZ=4096)
 *  - Dispatches AArch64 Linux syscall ABI (write, exit, exit_group, brk, clock_gettime, getpid, ...)
 *  - Validates all user pointers against domain page tables before reading/writing
 * When CONFIG_LINUX_PERSONALITY=0:
 *  - Module is completely omitted at compile/link time (zero code/symbol footprint!). */
#ifndef AUTOKERNEL_MMU_LINUX_PERSONALITY_H
#define AUTOKERNEL_MMU_LINUX_PERSONALITY_H

#include <stdint.h>
#include <stddef.h>
#include "domain.h"

#ifndef CONFIG_LINUX_PERSONALITY
#define CONFIG_LINUX_PERSONALITY 1
#endif

#if CONFIG_LINUX_PERSONALITY

extern volatile uint64_t g_linux_syscalls;
extern volatile uint64_t g_linux_stdout_bytes;
extern char g_linux_stdout_buf[128];

ak_domain_t *linux_personality_spawn_elf(uint32_t id,
                                         const char *name,
                                         const uint8_t *elf_bytes,
                                         size_t elf_len);

void linux_personality_dispatch_syscall(ak_domain_t *dom,
                                        ak_trap_frame_t *f,
                                        int *need_resched);

#endif /* CONFIG_LINUX_PERSONALITY */

#endif /* AUTOKERNEL_MMU_LINUX_PERSONALITY_H */
