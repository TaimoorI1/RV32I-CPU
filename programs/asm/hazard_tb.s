.section .text
.globl _start

_start:

    addi x8, x0, 10
    addi x9, x0, 8

    addi x10, x0, 75
    add x0, x0, x0
    add x0, x0, x0
    add x11, x10, x0

    addi x2, x0, 15
    add x3, x0, x2

    addi x4, x0, 50
    addi x5, x0, 16
    sw x4, 0(x5)
    lw x6, 0(x5)
    add x7, x6, x0

    addi x8, x0, 10
    addi x8, x0, 21
    add x9, x8, x0


halt:
    beq x0, x0, halt