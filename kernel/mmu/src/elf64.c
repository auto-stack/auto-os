/* AutoKernel MMU: Strict AArch64 ELF64 Static Loader (PT_LOAD + W^X + BSS zeroing). */
#include "elf64.h"
#include "palloc.h"

#define EI_NIDENT  16u
#define ELFCLASS64 2u
#define ELFDATA2LSB 1u
#define ET_EXEC    2u
#define EM_AARCH64 183u
#define PT_LOAD    1u

#define PF_X 1u
#define PF_W 2u
#define PF_R 4u

typedef struct {
    uint8_t  e_ident[EI_NIDENT];
    uint16_t e_type;
    uint16_t e_machine;
    uint32_t e_version;
    uint64_t e_entry;
    uint64_t e_phoff;
    uint64_t e_shoff;
    uint32_t e_flags;
    uint16_t e_ehsize;
    uint16_t e_phentsize;
    uint16_t e_phnum;
    uint16_t e_shentsize;
    uint16_t e_shnum;
    uint16_t e_shstrndx;
} __attribute__((packed)) elf64_ehdr_t;

typedef struct {
    uint32_t p_type;
    uint32_t p_flags;
    uint64_t p_offset;
    uint64_t p_vaddr;
    uint64_t p_paddr;
    uint64_t p_filesz;
    uint64_t p_memsz;
    uint64_t p_align;
} __attribute__((packed)) elf64_phdr_t;

ak_status_t elf64_load_into_domain(ak_pagetable_t *pt,
                                   const uint8_t *elf_bytes,
                                   size_t elf_len,
                                   ak_elf_loaded_t *out)
{
    if (!pt || !elf_bytes || !out || elf_len < sizeof(elf64_ehdr_t)) {
        return AK_EINVAL;
    }
    const elf64_ehdr_t *eh = (const elf64_ehdr_t *)elf_bytes;
    if (eh->e_ident[0] != 0x7fu || eh->e_ident[1] != 'E' ||
        eh->e_ident[2] != 'L'   || eh->e_ident[3] != 'F' ||
        eh->e_ident[4] != ELFCLASS64 || eh->e_ident[5] != ELFDATA2LSB) {
        return AK_EINVAL;
    }
    if (eh->e_type != ET_EXEC || eh->e_machine != EM_AARCH64 ||
        eh->e_phentsize != sizeof(elf64_phdr_t) || eh->e_phnum == 0u || eh->e_phnum > 16u) {
        return AK_EINVAL;
    }
    if (eh->e_phoff + (uint64_t)eh->e_phnum * sizeof(elf64_phdr_t) > elf_len) {
        return AK_EINVAL;
    }

    out->entry_va = eh->e_entry;
    out->segments_loaded = 0u;
    out->pages_mapped = 0u;

    const elf64_phdr_t *phdrs = (const elf64_phdr_t *)(elf_bytes + eh->e_phoff);
    for (uint16_t i = 0; i < eh->e_phnum; ++i) {
        const elf64_phdr_t *ph = &phdrs[i];
        if (ph->p_type != PT_LOAD || ph->p_memsz == 0ULL) {
            continue;
        }
        if (ph->p_filesz > ph->p_memsz || ph->p_offset + ph->p_filesz > elf_len) {
            return AK_EINVAL;
        }
        /* Strict W^X enforcement at ELF load time! */
        if ((ph->p_flags & PF_W) && (ph->p_flags & PF_X)) {
            return AK_EPERM;
        }

        uint32_t perm = AK_MAP_READ;
        if (ph->p_flags & PF_W) perm |= AK_MAP_WRITE;
        if (ph->p_flags & PF_X) perm |= AK_MAP_EXEC;

        uint64_t va_start = ph->p_vaddr & ~(AK_PAGE_SIZE - 1ULL);
        uint64_t va_end   = (ph->p_vaddr + ph->p_memsz + AK_PAGE_SIZE - 1ULL) & ~(AK_PAGE_SIZE - 1ULL);

        for (uint64_t va = va_start; va < va_end; va += AK_PAGE_SIZE) {
            uint64_t pa = palloc_alloc_page();
            if (!pa) {
                return AK_ENOMEM;
            }
            /* Copy overlapping bytes from ELF file into this freshly zeroed frame */
            uint64_t seg_file_start = ph->p_vaddr;
            uint64_t seg_file_end   = ph->p_vaddr + ph->p_filesz;
            uint64_t copy_start = (va > seg_file_start) ? va : seg_file_start;
            uint64_t copy_end   = ((va + AK_PAGE_SIZE) < seg_file_end) ? (va + AK_PAGE_SIZE) : seg_file_end;
            if (copy_start < copy_end) {
                uint64_t dst_off = copy_start - va;
                uint64_t src_off = ph->p_offset + (copy_start - ph->p_vaddr);
                uint8_t *dst = (uint8_t *)(uintptr_t)(pa + dst_off);
                const uint8_t *src = elf_bytes + src_off;
                for (uint64_t k = 0; k < (copy_end - copy_start); ++k) {
                    dst[k] = src[k];
                }
            }

            ak_status_t rc = mmu_map_user_page(pt, va, pa, perm);
            if (rc != AK_OK) {
                palloc_free_page(pa);
                return rc;
            }
            out->pages_mapped += 1u;
        }
        out->segments_loaded += 1u;
    }

    if (out->segments_loaded == 0u) {
        return AK_EINVAL;
    }
    return AK_OK;
}
