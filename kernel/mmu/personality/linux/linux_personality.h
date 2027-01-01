/* AutoKernel MMU: Pluggable Linux / POSIX Personality (AK-04 + AK-05 + AK-06).
 *
 * When CONFIG_LINUX_PERSONALITY=1:
 *  - ET_EXEC + ET_DYN (PIE R_AARCH64_RELATIVE) ELF64 loading + Linux AArch64 auxv stack
 *  - Dynamic virtual memory: `brk` + `mmap`/`munmap` (strict W^X enforced!)
 *  - Per-process FD table: stdout/stderr + `pipe2` + `dup`/`dup3` + `openat`/`fstat`/`read`/`write`/`close`
 *  - Multi-threading: `clone(CLONE_VM|CLONE_THREAD|CLONE_SETTLS)` + per-thread `TPIDR_EL0` + `futex(WAIT/WAKE)` + `gettid`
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
extern volatile uint64_t g_linux_pie_relocs;
extern volatile uint64_t g_linux_interp_loads;
extern volatile uint64_t g_linux_clones;
extern volatile uint64_t g_linux_forks;
extern volatile uint64_t g_linux_execs;
extern volatile uint64_t g_linux_signals;
extern volatile uint64_t g_linux_futex_wakes;
extern char g_linux_stdout_buf[1024];

ak_status_t  linux_personality_register_interp(const char *path,
                                               const uint8_t *elf_bytes,
                                               size_t elf_len);

ak_domain_t *linux_personality_spawn_elf_argv(uint32_t id,
                                              const char *name,
                                              const uint8_t *elf_bytes,
                                              size_t elf_len,
                                              uint32_t argc,
                                              const char *const *argv);

ak_domain_t *linux_personality_spawn_elf(uint32_t id,
                                         const char *name,
                                         const uint8_t *elf_bytes,
                                         size_t elf_len);

void linux_personality_dispatch_syscall(ak_domain_t *dom,
                                        ak_trap_frame_t *f,
                                        int *need_resched);

void linux_personality_try_deliver_signal_locked(ak_domain_t *dom, uint32_t cpu);

#endif /* CONFIG_LINUX_PERSONALITY */

#endif /* AUTOKERNEL_MMU_LINUX_PERSONALITY_H */
