/* ESP32-C3 ROM loads directly from flash 0. IRAM aliases DRAM at +0x700000. */
ENTRY(os126_start)
MEMORY {
    iram (rx) : ORIGIN = 0x40380000, LENGTH = 32K
    dram (rw) : ORIGIN = 0x3fc90000, LENGTH = 64K
}
SECTIONS {
    .text : {
        KEEP(*(.vectors))
        *(.text .text.*)
        . = ALIGN(4);
    } >iram
    .data : {
        /* First RAM segment in the image; esptool patches offset 0x20. */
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
    ASSERT(ORIGIN(iram) + LENGTH(iram) - 0x700000 <= ORIGIN(dram), "aliased RAM")
}
