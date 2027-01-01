/* Standalone AArch64 ET_DYN Dynamic Linker (`/lib/ld-ak.so`, loaded at AK_ELF_INTERP_BIAS).
 * Receives Linux AArch64 initial `sp` (argc/argv/envp/auxv), validates AT_PHDR/AT_PHENT/
 * AT_PHNUM/AT_PAGESZ/AT_BASE/AT_ENTRY + live program header memory, and hands off to AT_ENTRY! */
#include <stdint.h>
#include <stddef.h>

#define SYS_EXIT_GROUP 94

#define AT_NULL   0ULL
#define AT_PHDR   3ULL
#define AT_PHENT  4ULL
#define AT_PHNUM  5ULL
#define AT_PAGESZ 6ULL
#define AT_BASE   7ULL
#define AT_ENTRY  9ULL

static _Noreturn void ld_die(int code)
{
    register int64_t x0 __asm__("x0") = code;
    register int64_t x8 __asm__("x8") = SYS_EXIT_GROUP;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8) : "memory");
    for (;;) {}
}

/* Global pointer verifies ld-ak.elf's own ET_DYN R_AARCH64_RELATIVE relocation at 0x0080_0000! */
static uint64_t ld_magic_fn(void) { return 0x4C44414BULL; } /* "LDAK" */
typedef uint64_t (*magic_fn_t)(void);
static magic_fn_t volatile g_ld_magic = ld_magic_fn;

void ld_ak_main(const uint64_t *sp)
{
    if (g_ld_magic() != 0x4C44414BULL) {
        ld_die(61);
    }

    uint64_t argc = sp[0];
    const uint64_t *p = sp + 1u + argc + 1u; /* skip argc, argv[0..argc-1], NULL */
    while (*p != 0ULL) {
        ++p; /* skip envp */
    }
    ++p; /* advance to auxv */

    uint64_t at_phdr = 0, at_phent = 0, at_phnum = 0;
    uint64_t at_pagesz = 0, at_base = 0, at_entry = 0;

    for (uint32_t i = 0; i < 32u; ++i) {
        uint64_t key = p[0];
        uint64_t val = p[1];
        if (key == AT_NULL) break;
        if (key == AT_PHDR)   at_phdr = val;
        if (key == AT_PHENT)  at_phent = val;
        if (key == AT_PHNUM)  at_phnum = val;
        if (key == AT_PAGESZ) at_pagesz = val;
        if (key == AT_BASE)   at_base = val;
        if (key == AT_ENTRY)  at_entry = val;
        p += 2;
    }

    if (at_pagesz != 4096ULL) ld_die(62);
    if (at_base != 0x00800000ULL) ld_die(63);
    if (at_entry < 0x00600000ULL || at_entry >= 0x00700000ULL) ld_die(64);
    if (at_phdr < 0x00600000ULL || at_phent != 56ULL || at_phnum < 3ULL) ld_die(65);

    /* Dereference live AT_PHDR table in user memory and confirm first PHDR is PT_LOAD (1)! */
    uint32_t first_ptype = *(const volatile uint32_t *)(uintptr_t)at_phdr;
    if (first_ptype != 1u) {
        ld_die(66);
    }

    /* Handoff control directly to the dynamically loaded executable's AT_ENTRY! */
    typedef void (*app_entry_t)(uint64_t ld_base, uint64_t phdr_va, uint64_t phnum);
    app_entry_t entry = (app_entry_t)(uintptr_t)at_entry;
    entry(at_base, at_phdr, at_phnum);
    ld_die(67);
}

__asm__(
    ".section .text.entry, \"ax\"\n"
    ".global _user_start\n"
    ".type _user_start, %function\n"
    "_user_start:\n"
    "    mov x0, sp\n"
    "    bl  ld_ak_main\n"
    "1:  b   1b\n"
    ".previous\n"
);
