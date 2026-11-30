SOURCES = $(wildcard programs/asm/*.s)
HEXES = $(SOURCES:.s=.hex)
RISCV_PREFIX ?= riscv64-elf-

hex: $(HEXES)

programs/asm/%.hex: programs/asm/%.s
	$(RISCV_PREFIX)as -march=rv32i -mabi=ilp32 -o $(@:.hex=.o) $<
	$(RISCV_PREFIX)ld -m elf32lriscv -Ttext=0x0 -o $(@:.hex=.elf) $(@:.hex=.o)
	$(RISCV_PREFIX)objcopy -O verilog --verilog-data-width=4 -j .text $(@:.hex=.elf) $@