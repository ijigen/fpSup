/* fp 5.02: enable the firmware's own post-recording text log.
 * No hooks, resident task, streaming output, or capacity changes.
 * Native rec log-on takes no arguments; its three incoming arguments are
 * copied to saved registers but never dereferenced. The entry returns.
 */
.syntax unified
.arm
.text
entry:
    push {r4, lr}
    mov r4, sp
    bic sp, sp, #7
    movw ip, #0x73c8
    movt ip, #0xc040
    ldr r0, [ip]
    movw r1, #0x4070
    movt r1, #0xe92d
    cmp r0, r1
    bne decline
    /* Do not inherit a live UART/per-frame output callback. The supplied
     * card has neither; decline rather than changing somebody else's setup. */
    movw r2, #0x7f08
    movt r2, #0xc375
    ldr r0, [r2, #8]
    ldr r1, [r2, #12]
    orrs r0, r0, r1
    bne decline
    mov r0, #0
    mov r1, #0
    mov r2, #0
    blx ip
    mov r0, #0                 /* SL_KEEP: visible in LOAD.LOG */
    b done
decline:
    mov r0, #1                 /* SL_RELEASE */
done:
    mov sp, r4
    pop {r4, pc}
