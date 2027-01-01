/* AutoKernel MMU ARM64 Linker Script (QEMU virt RAM @ 0x4000_0000).
 * User binaries are genuine standalone ELF64 files loaded off VirtIO-MMIO disk! */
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
    . += 65536; /* 64 KiB CPU 0 EL1 boot/exception stack */
    __boot_stack_top = .;

    . = ALIGN(4096);
    __cpu1_stack_bottom = .;
    . += 16384; /* 16 KiB CPU 1 secondary EL1 stack */
    __cpu1_stack_top = .;

    . = ALIGN(4096);
    __kernel_end = .;
}
