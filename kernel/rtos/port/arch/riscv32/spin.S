/* RV32 busy-loop preemption probe: a0 = progress, a1 = spin_done, a2 = tag.
 * Zero calls, zero wfi/ecall/ebreak inside the loop. Verifies callee-saved
 * registers s1..s11, ra, mstatus.MIE and stack integrity after preemption. */
.text
.macro spin name
.align 4
.global \name
.type \name,@function
\name:
    addi sp, sp, -64
    sw ra,   0(sp)
    sw s1,   4(sp)
    sw s2,   8(sp)
    sw s3,  12(sp)
    sw s4,  16(sp)
    sw s5,  20(sp)
    sw s6,  24(sp)
    sw s7,  28(sp)
    sw s8,  32(sp)
    sw s9,  36(sp)
    sw s10, 40(sp)
    sw s11, 44(sp)
    sw a2,  48(sp)            /* stack tag */
    li t0, 1
    sw t0, 0(a0)
    li t1, 0x100000
    addi s1,  a2, 1
    addi s2,  a2, 2
    addi s3,  a2, 3
    addi s4,  a2, 4
    addi s5,  a2, 5
    addi s6,  a2, 6
    addi s7,  a2, 7
    addi s8,  a2, 8
    addi s9,  a2, 9
    addi s10, a2, 10
    addi s11, a2, 11
.global \name\()_begin
\name\()_begin:
    fence iorw, iorw
.Lagain\@:
    addi t0, t0, 1
    sw t0, 0(a0)
    fence iorw, iorw
    lw t2, 0(a1)
    bnez t2, .Lcheck\@
    bltu t0, t1, .Lagain\@
.global \name\()_end
\name\()_end:
    li a0, 1
    j .Lreturn\@
.global \name\()_resume
\name\()_resume:
.Lcheck\@:
    lw t2, 0(a0)
    li a0, 2
    bne t0, t2, .Lreturn\@
    lw t2, 0(sp)
    bne ra, t2, .Lreturn\@
    lw t2, 48(sp)
    bne a2, t2, .Lreturn\@
    csrr t2, mstatus
    andi t2, t2, 8
    beqz t2, .Lreturn\@
    /* Distinct error code 3 for s3 (x19) corruption negative control. */
    li a0, 3
    addi t2, a2, 3
    bne s3, t2, .Lreturn\@
    li a0, 2
    .irp k,1,2,4,5,6,7,8,9,10,11
    addi t2, a2, \k
    bne s\k, t2, .Lreturn\@
    .endr
    li a0, 0
.Lreturn\@:
    lw ra,   0(sp)
    lw s1,   4(sp)
    lw s2,   8(sp)
    lw s3,  12(sp)
    lw s4,  16(sp)
    lw s5,  20(sp)
    lw s6,  24(sp)
    lw s7,  28(sp)
    lw s8,  32(sp)
    lw s9,  36(sp)
    lw s10, 40(sp)
    lw s11, 44(sp)
    addi sp, sp, 64
    ret
.endm

spin low_spin
spin high_spin
