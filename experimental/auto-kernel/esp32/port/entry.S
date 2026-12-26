/* ESP32-S3 LX7. Only CPU0 interrupt 19 (level 2) is enabled. */
.section .vectors,"ax"
.global os126_vectors
os126_vectors:
    .rept 6
    j .Lhalt
    .balign 64
    .endr
    .org 0x180
    j os126_timer_irq
    .balign 64
    .rept 9
    j .Lhalt
    .balign 64
    .endr
.Lhalt:
    j .Lhalt

.text
.align 4
.global os126_start
.type os126_start,@function
os126_start:
    movi a2, 0
    wsr a2, intenable
    wsr a2, cpenable         /* no FPU / coprocessor context */
    movi a1, stack_top
    movi a3, os126_vectors
    wsr a3, vecbase
    wsr a2, ps               /* call0, no window exceptions, no nesting */
    rsync
    movi a0, 0
    call0 os126_boot
    j .Lhalt

/* Leaf ISR. No C calls, no register windows, SAR/loop registers untouched.
 * Confirm TG0/T0 status, acknowledge at the peripheral, count, return. */
.align 4
.global os126_timer_irq
.type os126_timer_irq,@function
os126_timer_irq:
    addi a1, a1, -16
    s32i a2, a1, 0
    s32i a3, a1, 4
    movi a2, 0x6001f000
    memw
    l32i a3, a2, 0x78
    bbci a3, 0, .Lunexpected
    movi a3, 1
    s32i a3, a2, 0x7c
    memw
    movi a2, irq_count
    l32i a3, a2, 0
    addi a3, a3, 1
    s32i a3, a2, 0
    memw
    l32i a2, a1, 0
    l32i a3, a1, 4
    addi a1, a1, 16
    rfi 2
.Lunexpected:
    j .Lhalt
