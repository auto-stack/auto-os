/* AutoKernel MMU: Strict AArch64 ELF64 Static Loader with W^X Enforcement. */
#ifndef AUTOKERNEL_MMU_ELF64_H
#define AUTOKERNEL_MMU_ELF64_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"
#include "mmu.h"

typedef struct {
    uint64_t entry_va;
    uint32_t segments_loaded;
    uint32_t pages_mapped;
} ak_elf_loaded_t;

ak_status_t elf64_load_into_domain(ak_pagetable_t *pt,
                                   const uint8_t *elf_bytes,
                                   size_t elf_len,
                                   ak_elf_loaded_t *out);

#endif /* AUTOKERNEL_MMU_ELF64_H */
