.section .text
.globl _start

_start:
    addi x2, x0, 15
    add x3, x0, x2

halt:
    beq x0, x0, halt