/* AutoKernel MMU ARM64 Linker Script (QEMU virt RAM @ 0x4000_0000).
 * Loaded at 0x4020_0000 to stay cleanly above QEMU's DTB at 0x4000_0000. */
ENTRY(_start)

SECTIONS {
    . = 0x40200000;
    __kernel_start = .;

    .text : ALIGN(4096) {
        KEEP(*(.text.boot))
        *(.text.vectors)
        *(.text .text.*)
    }

    .rodata : ALIGN(4096) {
        *(.rodata .rodata.*)
    }

    /* Dedicated 4 KiB-aligned EL0 user program payloads (placed before .bss so .bss stays NOBITS) */
    .user_alpha : ALIGN(4096) {
        __user_alpha_start = .;
        KEEP(*(.user_alpha))
        . = ALIGN(4096);
        __user_alpha_end = .;
    }

    .user_rogue : ALIGN(4096) {
        __user_rogue_start = .;
        KEEP(*(.user_rogue))
        . = ALIGN(4096);
        __user_rogue_end = .;
    }

    .data : ALIGN(4096) {
        *(.data .data.*)
    }

    .bss (NOLOAD) : ALIGN(4096) {
        __bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4096);
        __bss_end = .;
    }

    . = ALIGN(4096);
    __boot_stack_bottom = .;
    . += 65536; /* 64 KiB EL1 boot/exception stack */
    __boot_stack_top = .;

    . = ALIGN(4096);
    __kernel_end = .;
}
