/* RISC-V 32-bit bare-metal vectors, trap frame and synchronous yield.
 * Supports ESP32-C3 (INTC), ESP32-C6 (PLIC) and ESP32-P4 (CLIC). */
.section .vectors,"ax"
.balign 256
.option push
.option norvc
.global os126_vectors
os126_vectors:
#if defined(OS126_CHIP_ESP32P4)
    /* CLIC non-vectored mode (mtvec = base | 3, SHV = 0). */
    csrw mscratch, t0
    csrr t0, mcause
    bltz t0, .Lclic_irq
    j .Lhalt
.Lclic_irq:
    csrr t0, mscratch
    j os126_timer_irq
#else
    /* Vectored mtvec mode (mtvec = base | 1): entry 0 = exception, entry 4 = CPU IRQ 4. */
    j .Lhalt
    j .Lhalt
    j .Lhalt
    j .Lhalt
    j os126_timer_irq
    .rept 27
    j .Lhalt
    .endr
#endif
.option pop
.Lhalt:
    j .Lhalt

.text
.align 4
.global os126_start
.type os126_start,@function
os126_start:
    csrw mstatus, zero        /* MIE=0, FS=0 (no task FPU/DSP context) */
    la sp, stack_top
    la t0, os126_vectors
#if defined(OS126_CHIP_ESP32P4)
    ori t0, t0, 3
#else
    ori t0, t0, 1
#endif
    csrw mtvec, t0
    fence.i
    li ra, 0
    call os126_boot
    j .Lhalt

/* Save all 31 non-zero RV32 integer registers, mepc and mstatus on the
 * task's own 16-byte-aligned stack, then switch to the 8 KiB IRQ stack. */
.macro snapshot software
    addi sp, sp, -144
    sw zero,  0(sp)
    sw x1,    4(sp)
    sw x3,   12(sp)
    sw x4,   16(sp)
    sw x5,   20(sp)           /* save t0 before using it for original sp */
    addi x5, sp, 144
    sw x5,    8(sp)
    .irp n,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    sw x\n, (4 * \n)(sp)
    .endr
    .if \software
    la t0, yield_resume
    sw t0, 128(sp)
    li t0, 0x1880             /* MPP=3 (M-mode), MPIE=1, FS=0 */
    beqz a0, 1f
    li t0, 0x1800
1:
    sw t0, 132(sp)
    .else
    csrr t0, mepc
    sw t0, 128(sp)
    csrr t0, mstatus
    sw t0, 132(sp)
    .endif
    mv a0, sp
    la sp, irq_stack_top
.endm

.align 4
.global os126_timer_irq
.type os126_timer_irq,@function
os126_timer_irq:
    snapshot 0
    call os126_on_timer
    j os126_restore

/* Synchronous task switch from a threshold-masked critical section.
 * Switch masking from threshold to MIE=0 before saving the frame so mret
 * atomically re-enables interrupts on resume. */
.align 4
.global os126_yield
.type os126_yield,@function
os126_yield:
    csrci mstatus, 8
#if defined(OS126_CHIP_ESP32P4)
    li t0, 0x20800008
    li t1, 0
#elif defined(OS126_CHIP_ESP32C6)
    li t0, 0x20001090
    li t1, 1
#else
    li t0, 0x600c2194
    li t1, 1
#endif
    sw t1, 0(t0)
    fence iorw, iorw
    addi sp, sp, -16
    sw ra, 0(sp)
    sw s3, 4(sp)
    sw a1, 8(sp)
    mv s3, a1
    snapshot 1
    call os126_on_yield
    j os126_restore

.align 4
.global yield_resume
yield_resume:
    lw t0, 8(sp)
    li a0, 1
    bne s3, t0, .Lyield_done
    bne a1, t0, .Lyield_done
    lw t0, 0(sp)
    bne ra, t0, .Lyield_done
    csrr t0, mstatus
    andi t0, t0, 8
    beqz t0, .Lyield_done
    li a0, 0
.Lyield_done:
    lw s3, 4(sp)
    lw ra, 0(sp)
    addi sp, sp, 16
    ret

/* Launch a synthesized frame through the exact same restore path as IRQ exit. */
.align 4
.global os126_launch
.type os126_launch,@function
os126_launch:
    csrci mstatus, 8
.global os126_restore
os126_restore:
    mv t0, a0
    lw t1, 128(t0)
    csrw mepc, t1
    lw t1, 132(t0)
    csrw mstatus, t1
    lw x1,   4(t0)
    lw x3,  12(t0)
    lw x4,  16(t0)
    .irp n,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31
    lw x\n, (4 * \n)(t0)
    .endr
    lw x2,   8(t0)
    lw x5,  20(t0)
.global os126_mret
os126_mret:
    mret

/* Bound the IRQ acceptance window when leaving the outermost critical section. */
.align 4
.global unlock_irq
.type unlock_irq,@function
unlock_irq:
    bnez a0, .Lstay_masked
#if defined(OS126_CHIP_ESP32P4)
    li t0, 0x20800008
    li t1, 0
#elif defined(OS126_CHIP_ESP32C6)
    li t0, 0x20001090
    li t1, 1
#else
    li t0, 0x600c2194
    li t1, 1
#endif
    sw t1, 0(t0)
.global unlock_begin
unlock_begin:
    fence iorw, iorw
    nop
    nop
    ret
.global unlock_end
unlock_end:
.Lstay_masked:
    ret
