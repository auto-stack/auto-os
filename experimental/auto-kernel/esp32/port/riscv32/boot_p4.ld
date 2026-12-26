/* ESP32-P4 ROM loads directly from flash 0x2000. Unified HP SRAM below ROM buffer 0x4ff296b8. */
ENTRY(os126_start)
MEMORY {
    dram (rw) : ORIGIN = 0x4ff00000, LENGTH = 64K
    iram (rx) : ORIGIN = 0x4ff10000, LENGTH = 32K
}
SECTIONS {
    .text : {
        KEEP(*(.vectors))
        *(.text .text.*)
        . = ALIGN(4);
    } >iram
    .data : {
        os126_elf_hash = .;
        . += 32;
        *(.rodata .rodata.* .srodata .srodata.* .data .data.* .sdata .sdata.*)
        . = ALIGN(4);
    } >dram
    .bss (NOLOAD) : {
        bss_start = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(16);
        irq_stack_bottom = .;
        . += 8192;
        irq_stack_top = .;
        bss_end = .;
    } >dram
    stack_top = ORIGIN(dram) + LENGTH(dram);
    ASSERT(bss_end + 8192 <= stack_top, "reserve 8 KiB of stack")
    ASSERT(ORIGIN(iram) + LENGTH(iram) <= 0x4ff296b8, "below ROM shared buffers")
}
