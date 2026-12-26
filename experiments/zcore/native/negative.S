/* Separate counterexamples for V-02. Never modify the frozen hello-ac.elf. */
#include <asm/unistd.h>

    .file "negative.S"
    .section .rodata
payload:
    .ascii "Hello, world!\n"
    .byte 0

    .text
    .globl _start
_start:
    mov $__NR_write, %eax
    mov $1, %edi
    lea payload(%rip), %rsi
#if defined(EXTRA)
    mov $15, %edx
#else
    mov $14, %edx
#endif
    syscall
#if defined(FAULT)
    ud2
#elif defined(STDERR)
    mov $__NR_write, %eax
    mov $2, %edi
    mov $1, %edx
    syscall
#elif !defined(EXTRA) && !defined(EXIT7) && !defined(GROUP7)
#error "Choose EXTRA, STDERR, EXIT7, GROUP7 or FAULT"
#endif
#if defined(EXIT7) || defined(GROUP7)
    mov $7, %edi
#else
    xor %edi, %edi
#endif
#if defined(EXIT7)
    mov $__NR_exit, %eax
#else
    mov $__NR_exit_group, %eax
#endif
    syscall
    ud2
    .section .note.GNU-stack,"",@progbits
