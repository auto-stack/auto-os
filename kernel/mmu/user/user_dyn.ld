/* Strict W^X ET_DYN Dynamically Linked ELF64 Script with real PT_INTERP & mapped PHDRs. */
ENTRY(_user_start)

PHDRS {
    text    PT_LOAD    FILEHDR PHDRS FLAGS(5); /* PF_R | PF_X (maps ELF header + PHDRs for AT_PHDR!) */
    rodata  PT_LOAD    FLAGS(4);               /* PF_R */
    data    PT_LOAD    FLAGS(6);               /* PF_R | PF_W */
    dynamic PT_DYNAMIC FLAGS(6);               /* PF_R | PF_W */
    interp  PT_INTERP  FLAGS(4);               /* PF_R */
}

SECTIONS {
    . = SIZEOF_HEADERS;

    .text : {
        *(.text.entry)
        *(.text*)
    } :text

    . = ALIGN(0x1000);
    .interp : {
        KEEP(*(.interp))
    } :rodata :interp

    .rodata : {
        *(.rodata*)
    } :rodata

    . = ALIGN(0x1000);
    .dynamic : {
        *(.dynamic)
    } :data :dynamic

    .rela.dyn : {
        *(.rela.dyn)
        *(.rela.*)
    } :data

    .got : {
        *(.got)
        *(.got.plt)
    } :data

    .data : {
        *(.data*)
    } :data

    .bss : {
        *(.bss*)
        *(COMMON)
    } :data

    /DISCARD/ : {
        *(.comment)
        *(.note*)
        *(.eh_frame*)
        *(.gnu.hash)
        *(.hash)
        *(.dynsym)
        *(.dynstr)
        *(.gnu.version*)
    }
}
