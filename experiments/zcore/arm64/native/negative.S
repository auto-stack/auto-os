/* Each V-05 control writes the entire expected stdout prefix first. */
#include <asm/unistd.h>
.section .rodata
payload:
    .asciz "Hello, world!\n"
.text
.global _start
_start:
    mov x8, #__NR_write
    mov x0, #1
    adr x1, payload
#ifdef EXTRA
    mov x2, #15
#else
    mov x2, #14
#endif
    svc #0
#ifdef FAULT
    udf #0
#elif defined(STDERR)
    mov x8, #__NR_write
    mov x0, #2
    adr x1, payload
    mov x2, #1
    svc #0
#elif !defined(EXIT7) && !defined(EXTRA)
#error Choose FAULT, STDERR, EXIT7 or EXTRA
#endif
#ifdef EXIT7
    mov x8, #__NR_exit
    mov x0, #7
#else
    mov x8, #__NR_exit_group
    mov x0, #0
#endif
    svc #0
    udf #0
.section .note.GNU-stack,"",@progbits
