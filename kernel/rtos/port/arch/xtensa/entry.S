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

/* call0 frames live on each task's own stack. Preserve the interrupted
 * PS (EPS2), including its interrupt mask, and resume at the exact EPC2. */
.macro save_sr reg, offset
    rsr a0, \reg
    s32i a0, a1, \offset
.endm
.macro restore_sr reg, offset
    l32i a0, a1, \offset
    wsr a0, \reg
.endm

.macro snapshot software
    addi a1, a1, -128
    s32i a0, a1, 0
    movi a0, 128
    add a0, a1, a0
    s32i a0, a1, 4
    .irp n,2,3,4,5,6,7,8,9,10,11,12,13,14,15
    s32i a\n, a1, (4 * \n)
    .endr
    .if \software
    movi a0, yield_resume
    s32i a0, a1, 64
    s32i a2, a1, 68         /* PS from before the outer rsil */
    .else
    save_sr epc2,64
    save_sr eps2,68
    .endif
    save_sr sar,72
    save_sr lbeg,76
    save_sr lend,80
    save_sr lcount,84
    save_sr scompare1,88
    save_sr br,92
    save_sr acclo,96
    save_sr acchi,100
    save_sr m0,104
    save_sr m1,108
    save_sr m2,112
    save_sr m3,116
    rur.threadptr a0
    s32i a0, a1, 120
    mov a2, a1
    movi a1, irq_stack_top
    movi a0, 0
    wsr a0, lcount
    movi a0, 2
    wsr a0, ps
    rsync
.endm

.align 4
.global os126_timer_irq
.type os126_timer_irq,@function
os126_timer_irq:
    snapshot 0
    call0 os126_on_timer
    j os126_restore

/* Synchronous call0 switch under PS=2, before unmasking. No timer
 * acknowledge, no logical tick and no fabricated hardware exception. */
.align 4
.global os126_yield
.type os126_yield,@function
os126_yield:
    addi a1, a1, -16
    s32i a0, a1, 0
    s32i a13, a1, 4
    s32i a3, a1, 8
    mov a13, a3
    snapshot 1
    call0 os126_on_yield
    j os126_restore
.align 4
.global yield_resume
yield_resume:
    l32i a9, a1, 8
    movi a2, 1
    bne a13, a9, .Ldone
    bne a3, a9, .Ldone
    l32i a9, a1, 0
    bne a0, a9, .Ldone
    rsr a2, ps
.Ldone:
    l32i a13, a1, 4
    l32i a0, a1, 0
    addi a1, a1, 16
    ret

/* Launch a synthesized frame with the very same restore as interrupt exit. */
.align 4
.global os126_launch
.type os126_launch,@function
os126_launch:
    movi a0, 2
    wsr a0, ps
    rsync
.global os126_restore
os126_restore:
    mov a1, a2
    restore_sr epc2,64
    restore_sr eps2,68
    restore_sr sar,72
    restore_sr lbeg,76
    restore_sr lend,80
    restore_sr lcount,84
    restore_sr scompare1,88
    restore_sr br,92
    restore_sr acclo,96
    restore_sr acchi,100
    restore_sr m0,104
    restore_sr m1,108
    restore_sr m2,112
    restore_sr m3,116
    l32i a0, a1, 120
    wur.threadptr a0
    .irp n,2,3,4,5,6,7,8,9,10,11,12,13,14,15
    l32i a\n, a1, (4 * \n)
    .endr
    l32i a0, a1, 0
    l32i a1, a1, 4
    rsync
.global os126_rfi
os126_rfi:
    rfi 2

/* The pending-IRQ probe must be interrupted only after restoring the
 * outer PS. Bound the recognized window to this exact exit sequence. */
.align 4
.global unlock_irq
.type unlock_irq,@function
unlock_irq:
    wsr a2, ps
.global unlock_begin
unlock_begin:
    rsync
    nop
    nop
    ret
.global unlock_end
unlock_end:
