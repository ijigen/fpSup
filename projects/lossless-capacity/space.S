.syntax unified
.arm
.fpu vfpv3
.text
.macro ADDR reg, value
    movw \reg, #:lower16:\value
    movt \reg, #:upper16:\value
.endm
entry:
    ADDR r12, OFF_ENTRY
    adr r3, c_base
    add ip, r3, r12
    adr r3, bridge
    bx ip

setup_shim:
    /* Original site is a BL with no stack arguments; r6 is the recorder. */
    push {r4, lr}
    mov r4, sp
    bic sp, sp, #7
    mov r2, r6
    adr r3, bridge
    ldr ip, bridge + 4
    blx ip
    mov sp, r4
    pop {r4, pc}

debit_shim:
    push {r4, lr}
    mov r4, sp
    bic sp, sp, #7
    ldr r2, bridge
    ldr ip, bridge + 16
    blx ip
    mov sp, r4
    pop {r4, pc}

write_shim:
    /* Match Lossless's alignment and return-value preservation convention.
     * ticket is local to this invocation, never a global in-flight slot. */
    push {r0, r1, r2, r3, r4, r5, r6, lr}
    mov r5, sp
    bic sp, sp, #7
    sub sp, sp, #24
    add r3, sp, #8                 /* 12-byte ticket, 4 spare bytes */
    ldr r2, bridge
    ldr ip, bridge + 8
    blx ip
    ldm r5, {r0, r1, r2, r3}
    ldr ip, bridge + 20
    blx ip
    mrs r4, cpsr
    mov r6, r0
    str r1, [sp, #4]
    mov r2, r1
    mov r1, r0
    ldr r0, [r5]
    ldr r3, bridge
    add ip, sp, #8
    str ip, [sp]                  /* fifth argument: ticket */
    ldr ip, bridge + 12
    blx ip
    mov r0, r6
    ldr r1, [sp, #4]
    str r0, [r5]
    str r1, [r5, #4]
    msr cpsr_f, r4
    mov sp, r5
    pop {r0, r1, r2, r3, r4, r5, r6, pc}

clock_cap:
    /* Same native FPS lookup and arithmetic as C03A4AA0..C03A4ACC. */
    push {r4, lr}
    ADDR ip, 0xc0206e98
    blx ip
    ADDR ip, 0xc0207088
    blx ip
    ldr r0, [r0, #0x14]
    ADDR ip, 0xc02db1d8
    blx ip
    movw r0, #7200
    vmov s2, r0
    vcvt.f64.u32 d1, s2
    vmul.f64 d1, d1, d0
    vcvt.u32.f64 s4, d1
    vmov r0, s4
    add r0, r0, #1
    pop {r4, pc}
.balign 8
bridge:
    .word 0, 0, 0, 0, 0, 0
    .word clock_cap - bridge, setup_shim - bridge, write_shim - bridge, debit_shim - bridge
.balign 8
c_base:
