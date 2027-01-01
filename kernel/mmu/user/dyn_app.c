/* Standalone AArch64 ET_DYN Dynamically Linked App (`dyn_app.elf`) with real PT_INTERP.
 * Kernel loads both `dyn_app.elf` (at 0x0060_0000) and `/lib/ld-ak.so` (at 0x0080_0000),
 * jumps to `ld-ak.so`, which parses Linux `auxv` and transfers control here! */
#include <stdint.h>
#include <stddef.h>

#define SYS_WRITE      64
#define SYS_EXIT_GROUP 94

/* Real PT_INTERP segment requesting our standalone dynamic linker! */
const char ak_interp_path[] __attribute__((section(".interp"), used)) = "/lib/ld-ak.so";

/* Relocated pointer verifying dyn_app.elf's own R_AARCH64_RELATIVE table */
static const char *volatile g_dyn_banner = "DYN_INTERP_AUXV_OK\n";

static inline int64_t lsys3(int64_t nr, int64_t a0, int64_t a1, int64_t a2)
{
    register int64_t x0 __asm__("x0") = a0;
    register int64_t x1 __asm__("x1") = a1;
    register int64_t x2 __asm__("x2") = a2;
    register int64_t x8 __asm__("x8") = nr;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x8) : "memory");
    return x0;
}

static _Noreturn void app_exit(int code)
{
    lsys3(SYS_EXIT_GROUP, code, 0, 0);
    for (;;) {}
}

__attribute__((section(".text.entry")))
void _user_start(uint64_t ld_base, uint64_t phdr_va, uint64_t phnum)
{
    if (ld_base != 0x00800000ULL) app_exit(71);
    if (phdr_va < 0x00600000ULL || phnum < 3ULL) app_exit(72);

    if (lsys3(SYS_WRITE, 1, (int64_t)(uintptr_t)g_dyn_banner, 19) != 19) {
        app_exit(73);
    }
    app_exit(0);
}
