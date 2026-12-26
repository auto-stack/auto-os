/* ROM loads the image directly. IRAM aliases DRAM at a 0x6f0000 offset. */
ENTRY(os126_start)
MEMORY {
    iram (rx) : ORIGIN = 0x40378000, LENGTH = 32K
    dram (rw) : ORIGIN = 0x3fc90000, LENGTH = 64K
}
SECTIONS {
    .text : {
        KEEP(*(.vectors))
        *(.literal .literal.* .text .text.*)
        . = ALIGN(4);
    } >iram
    .data : {
        /* First RAM segment in the image, esptool patches offset 0x20. */
        os126_elf_hash = .;
        . += 32;
        *(.rodata .rodata.* .data .data.* .sdata .sdata.*)
        . = ALIGN(4);
    } >dram
    .bss (NOLOAD) : {
        bss_start = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(4);
        . = ALIGN(16);
        irq_stack_bottom = .;
        . += 8192;
        irq_stack_top = .;
        bss_end = .;
    } >dram
    stack_top = ORIGIN(dram) + LENGTH(dram);
    ASSERT(bss_end + 8192 <= stack_top, "reserve 8 KiB of stack")
    ASSERT(ORIGIN(iram) + LENGTH(iram) - 0x6f0000 <= ORIGIN(dram), "aliased RAM")
}
