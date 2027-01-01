/* Pure EL0 User-Space Green-Thread Context Switch (zero kernel syscalls!).
 * void gt_switch(uint64_t **old_sp, uint64_t *new_sp);
 * Saves callee-saved registers x19..x30 on current green-thread stack, swaps SP, restores. */
.text
.align 4
.global gt_switch
.type gt_switch, %function
gt_switch:
    sub sp, sp, #96
    stp x19, x20, [sp, #0]
    stp x21, x22, [sp, #16]
    stp x23, x24, [sp, #32]
    stp x25, x26, [sp, #48]
    stp x27, x28, [sp, #64]
    stp x29, x30, [sp, #80]
    mov x2, sp
    str x2, [x0]
    mov sp, x1
    ldp x19, x20, [sp, #0]
    ldp x21, x22, [sp, #16]
    ldp x23, x24, [sp, #32]
    ldp x25, x26, [sp, #48]
    ldp x27, x28, [sp, #64]
    ldp x29, x30, [sp, #80]
    add sp, sp, #96
    ret
