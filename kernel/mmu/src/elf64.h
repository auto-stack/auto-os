/* AutoKernel MMU: AArch64 ELF64 Static, PIE (ET_DYN), and PT_INTERP Dynamic Loader. */
#ifndef AUTOKERNEL_MMU_ELF64_H
#define AUTOKERNEL_MMU_ELF64_H

#include <stdint.h>
#include <stddef.h>
#include "autokernel/ak_types.h"
#include "mmu.h"

#define AK_ELF_PIE_BIAS    0x00600000ULL
#define AK_ELF_INTERP_BIAS 0x00800000ULL

typedef struct {
    uint64_t entry_va;
    uint64_t load_bias;
    uint64_t phdr_va;
    uint16_t phent;
    uint16_t phnum;
    uint32_t segments_loaded;
    uint32_t pages_mapped;
    uint32_t relocs_applied;
    uint8_t  is_pie;
    uint8_t  has_interp;
    char     interp_path[48];
} ak_elf_loaded_t;

ak_status_t elf64_load_with_bias(ak_pagetable_t *pt,
                                 const uint8_t *elf_bytes,
                                 size_t elf_len,
                                 uint64_t pie_bias,
                                 ak_elf_loaded_t *out);

ak_status_t elf64_load_into_domain(ak_pagetable_t *pt,
                                   const uint8_t *elf_bytes,
                                   size_t elf_len,
                                   ak_elf_loaded_t *out);

#endif /* AUTOKERNEL_MMU_ELF64_H */
