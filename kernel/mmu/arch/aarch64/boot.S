/* AutoKernel MMU ARM64 Boot, Exception Vectors, and EL1 <-> EL0 Trap Frame.
 *
 * Works identically on QEMU virt GICv3 under BOTH TCG and Hardware KVM:
 *  - Drops EL2 -> EL1 cleanly if entered at EL2; proceeds directly if entered at EL1 (KVM).
 *  - Installs 2 KiB-aligned VBAR_EL1 exception vector table.
 *  - Saves/restores full 288-byte trap frame (x0..x30, sp_el0, elr_el1, spsr_el1, tpidr_el0). */

.section .text.boot, "ax"
.global _start
.type _start, %function
_start:
    /* Mask DAIF interrupts */
    msr daifset, #0xf

    /* Check CurrentEL[3:2]: if EL2 (2), drop cleanly to EL1h */
    mrs x0, CurrentEL
    lsr x0, x0, #2
    cmp x0, #2
    b.ne .Lat_el1

    /* Configure EL1 AArch64 execution state */
    mov x0, #(1 << 31)          /* HCR_EL2.RW = 1 (EL1 is AArch64) */
    msr hcr_el2, x0
    mov x0, #0x3                /* CNTHCTL_EL2: allow EL1/EL0 physical counter */
    msr cnthctl_el2, x0
    msr cntvoff_el2, xzr        /* Zero virtual counter offset */
    mov x0, #0x3c5              /* DAIF masked, EL1h (SP_EL1) */
    msr spsr_el2, x0
    adr x0, .Lat_el1
    msr elr_el2, x0
    eret

.Lat_el1:
    /* Enable FP/SIMD access in EL1/EL0 (prevent unexpected traps) */
    mov x0, #(3 << 20)
    msr cpacr_el1, x0
    isb

    /* Set EL1 stack pointer */
    adrp x0, __boot_stack_top
    add  x0, x0, :lo12:__boot_stack_top
    mov  sp, x0

    /* Zero BSS */
    adrp x0, __bss_start
    add  x0, x0, :lo12:__bss_start
    adrp x1, __bss_end
    add  x1, x1, :lo12:__bss_end
1:
    cmp  x0, x1
    b.hs 2f
    str  xzr, [x0], #8
    b    1b
2:
    /* Install VBAR_EL1 */
    adrp x0, ak_vectors
    add  x0, x0, :lo12:ak_vectors
    msr  vbar_el1, x0
    isb

    /* Enter C Framekernel entry point */
    bl   ak_mmu_main

.Lhalt:
    wfi
    b    .Lhalt

/* ==================== Trap Frame Layout (288 bytes) ====================
 *  [0..239]  x0..x29
 *  [240]     x30 (LR)
 *  [248]     sp_el0
 *  [256]     elr_el1
 *  [264]     spsr_el1
 *  [272]     tpidr_el0
 *  [280]     reserved (16-byte stack alignment)
 */
.macro SAVE_TRAP_FRAME
    sub sp, sp, #288
    stp x0,  x1,  [sp, #0]
    stp x2,  x3,  [sp, #16]
    stp x4,  x5,  [sp, #32]
    stp x6,  x7,  [sp, #48]
    stp x8,  x9,  [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    stp x18, x19, [sp, #144]
    stp x20, x21, [sp, #160]
    stp x22, x23, [sp, #176]
    stp x24, x25, [sp, #192]
    stp x26, x27, [sp, #208]
    stp x28, x29, [sp, #224]
    mrs x0,  sp_el0
    stp x30, x0,  [sp, #240]
    mrs x0,  elr_el1
    mrs x1,  spsr_el1
    stp x0,  x1,  [sp, #256]
    mrs x0,  tpidr_el0
    stp x0,  xzr, [sp, #272]
.endm

.macro RESTORE_TRAP_FRAME
    ldr x0,  [sp, #272]
    msr tpidr_el0, x0
    ldp x0,  x1,  [sp, #256]
    msr elr_el1,  x0
    msr spsr_el1, x1
    ldp x30, x0,  [sp, #240]
    msr sp_el0,   x0
    ldp x28, x29, [sp, #224]
    ldp x26, x27, [sp, #208]
    ldp x24, x25, [sp, #192]
    ldp x22, x23, [sp, #176]
    ldp x20, x21, [sp, #160]
    ldp x18, x19, [sp, #144]
    ldp x16, x17, [sp, #128]
    ldp x14, x15, [sp, #112]
    ldp x12, x13, [sp, #96]
    ldp x10, x11, [sp, #80]
    ldp x8,  x9,  [sp, #64]
    ldp x6,  x7,  [sp, #48]
    ldp x4,  x5,  [sp, #32]
    ldp x2,  x3,  [sp, #16]
    ldp x0,  x1,  [sp, #0]
    add sp, sp, #288
    eret
.endm

.section .text.vectors, "ax"
.balign 2048
.global ak_vectors
ak_vectors:
    /* Current EL with SP0 (offsets 0x000..0x180) */
    .balign 128
    b .Lvec_el1_sync
    .balign 128
    b .Lvec_el1_irq
    .balign 128
    b .Lvec_unhandled
    .balign 128
    b .Lvec_unhandled

    /* Current EL with SPx (offsets 0x200..0x380) */
    .balign 128
    b .Lvec_el1_sync
    .balign 128
    b .Lvec_el1_irq
    .balign 128
    b .Lvec_unhandled
    .balign 128
    b .Lvec_unhandled

    /* Lower EL using AArch64 (EL0 -> EL1, offsets 0x400..0x580) */
    .balign 128
    b .Lvec_el0_sync
    .balign 128
    b .Lvec_el0_irq
    .balign 128
    b .Lvec_unhandled
    .balign 128
    b .Lvec_unhandled

    /* Lower EL using AArch32 (unused, offsets 0x600..0x780) */
    .balign 128
    b .Lvec_unhandled
    .balign 128
    b .Lvec_unhandled
    .balign 128
    b .Lvec_unhandled
    .balign 128
    b .Lvec_unhandled

.text
.Lvec_el1_sync:
    SAVE_TRAP_FRAME
    mov x0, sp
    mrs x1, esr_el1
    mrs x2, far_el1
    bl  ak_on_el1_sync
    RESTORE_TRAP_FRAME

.Lvec_el1_irq:
    SAVE_TRAP_FRAME
    mov x0, sp
    bl  ak_on_irq
    RESTORE_TRAP_FRAME

.Lvec_el0_sync:
    SAVE_TRAP_FRAME
    mov x0, sp
    mrs x1, esr_el1
    mrs x2, far_el1
    bl  ak_on_el0_sync
    /* ak_on_el0_sync returns pointer to next domain's TrapFrame (or returns to scheduler) */
    mov sp, x0
    RESTORE_TRAP_FRAME

.Lvec_el0_irq:
    SAVE_TRAP_FRAME
    mov x0, sp
    bl  ak_on_irq
    mov sp, x0
    RESTORE_TRAP_FRAME

.Lvec_unhandled:
    SAVE_TRAP_FRAME
    mov x0, sp
    mrs x1, esr_el1
    mrs x2, far_el1
    bl  ak_on_unhandled
    b   .Lhalt

/* Enter EL0 user domain from EL1 scheduler using a pre-populated TrapFrame pointer (x0).
 * Does NOT return until the domain traps back into EL1 and the scheduler picks another frame. */
.global ak_enter_frame
.type ak_enter_frame, %function
ak_enter_frame:
    mov sp, x0
    RESTORE_TRAP_FRAME

/* ==================== SMP Secondary Core Entry (PSCI CPU_ON target) ==================== */
.global ak_secondary_entry
.type ak_secondary_entry, %function
ak_secondary_entry:
    msr daifset, #0xf
    mrs x1, CurrentEL
    lsr x1, x1, #2
    cmp x1, #2
    b.ne .Lsec_el1

    mov x1, #(1 << 31)          /* HCR_EL2.RW = 1 */
    msr hcr_el2, x1
    mov x1, #0x3                /* CNTHCTL_EL2 */
    msr cnthctl_el2, x1
    msr cntvoff_el2, xzr
    mov x1, #0x3c5              /* EL1h, DAIF masked */
    msr spsr_el2, x1
    adr x1, .Lsec_el1
    msr elr_el2, x1
    eret

.Lsec_el1:
    mov x1, #(3 << 20)
    msr cpacr_el1, x1
    isb
    adrp x1, __cpu1_stack_top
    add  x1, x1, :lo12:__cpu1_stack_top
    mov  sp, x1
    adrp x1, ak_vectors
    add  x1, x1, :lo12:ak_vectors
    msr  vbar_el1, x1
    isb
    /* x0 holds PSCI context_id (cpu_id = 1) */
    bl   ak_secondary_main
.Lsec_halt:
    wfi
    b    .Lsec_halt
