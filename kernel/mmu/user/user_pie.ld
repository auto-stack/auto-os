/* Standalone ET_DYN PIE User ELF64 Linker Script (Strict W^X + PT_DYNAMIC for R_AARCH64_RELATIVE). */
ENTRY(_user_start)

PHDRS {
    text    PT_LOAD    FLAGS(5); /* PF_R | PF_X */
    rodata  PT_LOAD    FLAGS(4); /* PF_R */
    data    PT_LOAD    FLAGS(6); /* PF_R | PF_W */
    dynamic PT_DYNAMIC FLAGS(6);
}

SECTIONS {
    . = 0x0;
    .text : ALIGN(4096) {
        KEEP(*(.text.entry))
        *(.text .text.*)
    } :text

    . = ALIGN(4096);
    .rodata : ALIGN(4096) {
        *(.rodata .rodata.*)
        *(.rela.dyn)
    } :rodata

    . = ALIGN(4096);
    .data.rel.ro : ALIGN(4096) {
        *(.data.rel.ro .data.rel.ro.*)
    } :data
    .dynamic : {
        *(.dynamic)
    } :data :dynamic
    .got : {
        *(.got .got.plt)
    } :data
    .data : {
        *(.data .data.*)
    } :data
    .bss : ALIGN(16) {
        *(.bss .bss.*)
        *(COMMON)
    } :data

    /DISCARD/ : {
        *(.comment)
        *(.note*)
        *(.eh_frame*)
        *(.dynsym)
        *(.dynstr)
        *(.hash)
        *(.gnu.hash)
    }
}
