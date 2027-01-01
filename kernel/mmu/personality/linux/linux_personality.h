/* AutoKernel MMU: Pluggable Linux / POSIX Personality (AK-04 + AK-05 Phase 1).
 *
 * When CONFIG_LINUX_PERSONALITY=1:
 *  - Linux AArch64 initial EL0 stack (argc, argv, envp, auxv w/ AT_PAGESZ=4096)
 *  - Dynamic virtual memory: `brk` heap + `mmap`/`munmap` (strict W^X enforced!)
 *  - Per-domain FD table: stdout/stderr + `pipe2` + `dup`/`dup3` + `read`/`write`/`close`
 *  - Modular read-only VFS (`openat` + `fstat` + `read` on `/etc/autokernel-release`)
 *  - `clock_gettime`, `getpid`, `set_tid_address`, `exit`, `exit_group`
 * When CONFIG_LINUX_PERSONALITY=0:
 *  - Entire module omitted at compile/link time (zero code/symbol footprint!). */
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
extern volatile uint64_t g_linux_mmap_pages;
extern volatile uint64_t g_linux_munmap_pages;
extern volatile uint64_t g_linux_wx_denied;
extern volatile uint64_t g_linux_pipes_created;
extern char g_linux_stdout_buf[256];

ak_domain_t *linux_personality_spawn_elf(uint32_t id,
                                         const char *name,
                                         const uint8_t *elf_bytes,
                                         size_t elf_len);

void linux_personality_dispatch_syscall(ak_domain_t *dom,
                                        ak_trap_frame_t *f,
                                        int *need_resched);

#endif /* CONFIG_LINUX_PERSONALITY */

#endif /* AUTOKERNEL_MMU_LINUX_PERSONALITY_H */
