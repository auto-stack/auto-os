/* AutoKernel MMU: AArch64 ELF64 Loader supporting ET_EXEC + ET_DYN (PIE R_AARCH64_RELATIVE) + W^X. */
#include "elf64.h"
#include "palloc.h"

#define EI_NIDENT  16u
#define ELFCLASS64 2u
#define ELFDATA2LSB 1u
#define ET_EXEC    2u
#define ET_DYN     3u
#define EM_AARCH64 183u

#define PT_LOAD    1u
#define PT_DYNAMIC 2u
#define PT_INTERP  3u

#define PF_X 1u
#define PF_W 2u
#define PF_R 4u

#define DT_NULL    0
#define DT_RELA    7
#define DT_RELASZ  8
#define DT_RELAENT 9

#define R_AARCH64_RELATIVE 1027u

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

typedef struct {
    int64_t  d_tag;
    uint64_t d_val;
} __attribute__((packed)) elf64_dyn_t;

typedef struct {
    uint64_t r_offset;
    uint64_t r_info;
    int64_t  r_addend;
} __attribute__((packed)) elf64_rela_t;

static ak_status_t apply_pie_relocations(ak_pagetable_t *pt,
                                         const elf64_phdr_t *dyn_ph,
                                         uint64_t load_bias,
                                         uint32_t *out_applied)
{
    uint64_t dyn_va = load_bias + dyn_ph->p_vaddr;
    uint64_t dyn_cnt = dyn_ph->p_memsz / sizeof(elf64_dyn_t);
    uint64_t rela_off = 0ULL;
    uint64_t rela_sz = 0ULL;
    uint64_t rela_ent = sizeof(elf64_rela_t);

    for (uint64_t i = 0; i < dyn_cnt; ++i) {
        uint64_t pa = mmu_va_to_pa_kernel(pt, dyn_va + i * sizeof(elf64_dyn_t));
        if (!pa) return AK_EFAULT;
        const elf64_dyn_t *d = (const elf64_dyn_t *)(uintptr_t)pa;
        if (d->d_tag == DT_NULL) break;
        if (d->d_tag == DT_RELA) rela_off = d->d_val;
        else if (d->d_tag == DT_RELASZ) rela_sz = d->d_val;
        else if (d->d_tag == DT_RELAENT && d->d_val > 0ULL) rela_ent = d->d_val;
    }
    if (rela_sz == 0ULL || rela_ent < sizeof(elf64_rela_t)) {
        return AK_OK;
    }

    uint64_t count = rela_sz / rela_ent;
    for (uint64_t i = 0; i < count; ++i) {
        uint64_t rpa = mmu_va_to_pa_kernel(pt, load_bias + rela_off + i * rela_ent);
        if (!rpa) return AK_EFAULT;
        const elf64_rela_t *r = (const elf64_rela_t *)(uintptr_t)rpa;
        uint32_t rtype = (uint32_t)(r->r_info & 0xffffffffULL);
        if (rtype == R_AARCH64_RELATIVE) {
            uint64_t target_pa = mmu_va_to_pa_kernel(pt, load_bias + r->r_offset);
            if (!target_pa) return AK_EFAULT;
            *(uint64_t *)(uintptr_t)target_pa = (uint64_t)((int64_t)load_bias + r->r_addend);
            *out_applied += 1u;
        }
    }
    return AK_OK;
}

ak_status_t elf64_load_with_bias(ak_pagetable_t *pt,
                                 const uint8_t *elf_bytes,
                                 size_t elf_len,
                                 uint64_t pie_bias,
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
    if ((eh->e_type != ET_EXEC && eh->e_type != ET_DYN) || eh->e_machine != EM_AARCH64 ||
        eh->e_phentsize != sizeof(elf64_phdr_t) || eh->e_phnum == 0u || eh->e_phnum > 16u) {
        return AK_EINVAL;
    }
    if (eh->e_phoff + (uint64_t)eh->e_phnum * sizeof(elf64_phdr_t) > elf_len) {
        return AK_EINVAL;
    }

    uint64_t load_bias = (eh->e_type == ET_DYN) ? pie_bias : 0ULL;
    out->entry_va = load_bias + eh->e_entry;
    out->load_bias = load_bias;
    out->phdr_va = 0ULL;
    out->phent = eh->e_phentsize;
    out->phnum = eh->e_phnum;
    out->segments_loaded = 0u;
    out->pages_mapped = 0u;
    out->relocs_applied = 0u;
    out->is_pie = (eh->e_type == ET_DYN) ? 1u : 0u;
    out->has_interp = 0u;
    out->interp_path[0] = '\0';

    const elf64_phdr_t *phdrs = (const elf64_phdr_t *)(elf_bytes + eh->e_phoff);
    const elf64_phdr_t *dyn_ph = NULL;

    for (uint16_t i = 0; i < eh->e_phnum; ++i) {
        const elf64_phdr_t *ph = &phdrs[i];
        if (ph->p_type == PT_DYNAMIC) {
            dyn_ph = ph;
            continue;
        }
        if (ph->p_type == PT_INTERP) {
            if (ph->p_offset + ph->p_filesz > elf_len || ph->p_filesz == 0ULL) {
                return AK_EINVAL;
            }
            out->has_interp = 1u;
            size_t n = (ph->p_filesz < sizeof(out->interp_path) - 1u)
                           ? (size_t)ph->p_filesz
                           : (sizeof(out->interp_path) - 1u);
            for (size_t k = 0; k < n; ++k) {
                out->interp_path[k] = (char)elf_bytes[ph->p_offset + k];
            }
            out->interp_path[n] = '\0';
            continue;
        }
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
        if (out->phdr_va == 0ULL && ph->p_offset <= eh->e_phoff &&
            eh->e_phoff < ph->p_offset + ph->p_filesz) {
            out->phdr_va = load_bias + ph->p_vaddr + (eh->e_phoff - ph->p_offset);
        }

        uint32_t perm = AK_MAP_READ;
        if (ph->p_flags & PF_W) perm |= AK_MAP_WRITE;
        if (ph->p_flags & PF_X) perm |= AK_MAP_EXEC;

        uint64_t seg_va   = load_bias + ph->p_vaddr;
        uint64_t va_start = seg_va & ~(AK_PAGE_SIZE - 1ULL);
        uint64_t va_end   = (seg_va + ph->p_memsz + AK_PAGE_SIZE - 1ULL) & ~(AK_PAGE_SIZE - 1ULL);

        for (uint64_t va = va_start; va < va_end; va += AK_PAGE_SIZE) {
            uint64_t pa = mmu_va_to_pa_kernel(pt, va);
            int newly_alloc = 0;
            if (!pa) {
                pa = palloc_alloc_page();
                if (!pa) return AK_ENOMEM;
                newly_alloc = 1;
            }
            uint64_t seg_file_start = seg_va;
            uint64_t seg_file_end   = seg_va + ph->p_filesz;
            uint64_t copy_start = (va > seg_file_start) ? va : seg_file_start;
            uint64_t copy_end   = ((va + AK_PAGE_SIZE) < seg_file_end) ? (va + AK_PAGE_SIZE) : seg_file_end;
            if (copy_start < copy_end) {
                uint64_t dst_off = copy_start - va;
                uint64_t src_off = ph->p_offset + (copy_start - seg_va);
                uint8_t *dst = (uint8_t *)(uintptr_t)(pa + dst_off);
                const uint8_t *src = elf_bytes + src_off;
                for (uint64_t k = 0; k < (copy_end - copy_start); ++k) {
                    dst[k] = src[k];
                }
            }

            if (newly_alloc) {
                ak_status_t rc = mmu_map_user_page(pt, va, pa, perm);
                if (rc != AK_OK) {
                    palloc_free_page(pa);
                    return rc;
                }
                out->pages_mapped += 1u;
            }
        }
        out->segments_loaded += 1u;
    }

    if (out->segments_loaded == 0u) {
        return AK_EINVAL;
    }

    if (out->is_pie && dyn_ph != NULL) {
        ak_status_t rrc = apply_pie_relocations(pt, dyn_ph, load_bias, &out->relocs_applied);
        if (rrc != AK_OK) {
            return rrc;
        }
    }
    return AK_OK;
}

ak_status_t elf64_load_into_domain(ak_pagetable_t *pt,
                                   const uint8_t *elf_bytes,
                                   size_t elf_len,
                                   ak_elf_loaded_t *out)
{
    return elf64_load_with_bias(pt, elf_bytes, elf_len, AK_ELF_PIE_BIAS, out);
}
