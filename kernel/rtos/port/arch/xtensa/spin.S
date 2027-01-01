/* a2 = task progress, a3 = own resume flag, a4 = per-tick register tag.
 * Neither task touches timer registers here. A missing tick times out. */
.text
.macro spin name
.align 4
.global \name
.type \name,@function
\name:
    addi a1, a1, -32
    s32i a0, a1, 0
    s32i a12, a1, 4
    s32i a13, a1, 8
    s32i a14, a1, 12
    s32i a15, a1, 16
    mov a5, a3
    movi a6, 1
    s32i a6, a2, 0
    movi a7, 0x100000
    mov a8, a4
    wsr a8, sar
    wsr a8, scompare1
    /* Distinct loop bounds outside executable RAM. */
    addi a9, a8, 32
    wsr a9, lbeg
    addi a9, a8, 64
    wsr a9, lend
    wsr a8, lcount
    addi a12, a8, 12
    addi a13, a8, 13
    addi a14, a8, 14
    addi a15, a8, 15
    s32i a8, a1, 20
    rsync
.global \name\()_begin
\name\()_begin:
    memw
.Lagain\@:
    addi a6, a6, 1
    s32i a6, a2, 0
    memw
    l32i a9, a5, 0
    bnez a9, .Lcheck\@
    bltu a6, a7, .Lagain\@
.global \name\()_end
\name\()_end:
    movi a2, 1
    j .Lreturn\@
.global \name\()_resume
\name\()_resume:
.Lcheck\@:
    l32i a9, a2, 0
    movi a2, 2
    bne a6, a9, .Lreturn\@
    l32i a9, a1, 0
    bne a0, a9, .Lreturn\@
    mov a9, a4
    bne a8, a9, .Lreturn\@
    l32i a10, a1, 20
    bne a10, a9, .Lreturn\@
    rsr a10, sar
    bne a10, a9, .Lreturn\@
    rsr a10, scompare1
    bne a10, a9, .Lreturn\@
    rsr a10, ps
    bnez a10, .Lreturn\@
    rsr a10, lbeg
    addi a11, a9, 32
    bne a10, a11, .Lreturn\@
    rsr a10, lend
    addi a11, a9, 64
    bne a10, a11, .Lreturn\@
    rsr a10, lcount
    bne a10, a9, .Lreturn\@
    /* Distinguish an a13 mismatch from timeout and other failures. */
    movi a2, 3
    addi a10, a9, 13
    bne a13, a10, .Lreturn\@
    movi a2, 2
    .irp n,12,14,15
    addi a10, a9, \n
    bne a\n, a10, .Lreturn\@
    .endr
    movi a2, 0
.Lreturn\@:
    movi a9, 0
    wsr a9, lcount
    l32i a0, a1, 0
    l32i a12, a1, 4
    l32i a13, a1, 8
    l32i a14, a1, 12
    l32i a15, a1, 16
    addi a1, a1, 32
    ret
.endm

spin low_spin
spin high_spin
