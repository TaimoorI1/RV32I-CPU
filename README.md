# RV32I CPU

A five-stage pipelined RISC-V (RV32I) processor built from scratch in Verilog and SystemVerilog. Retired instructions from directed test programs are checked against an independent Python reference model.

I started this project to understand how processors work beneath the software layer. It began as a single-cycle core, which remains in the repository alongside the pipelined implementation.

## At a glance

- **38 of the 40 base RV32I instructions.** `ECALL` and `EBREAK` are not implemented; `FENCE` is a no-op.
- **Five stages:** IF, ID, EX, MEM and WB, with stalling, flushing and forwarding.
- **Exhaustive decoder testing:** all 131,072 `opcode` / `funct3` / `funct7` combinations, plus 43 directed checks.
- **Differential verification:** both cores use the same instruction-by-instruction retirement trace checker.
- **Negative testing:** 10 deliberately corrupted traces that the checker must reject.
- **One command:** `sh run_test.sh` runs all 13 regression test groups.

## Architecture

![Five-stage RV32I pipeline with forwarding into ID, hazard detection, and control-flow redirection](docs/pipeline.svg)

The pipelined core is [`cpu/cpu_pipe.sv`](cpu/cpu_pipe.sv). The four pipeline registers are packed structs with `valid` bits used to suppress side effects from empty or flushed pipeline slots.

### Hazard handling

| Situation | CPU behavior | Cost |
| --- | --- | --- |
| Instruction in EX writes a register that the instruction in ID reads | Hold PC and IF/ID; insert a bubble into ID/EX | 1 cycle |
| Producing instruction in MEM | Forward the available writeback value, including load data, into ID | No additional stall |
| Producing instruction in WB | Forward the writeback value into ID | No additional stall |
| Taken branch, `JAL` or `JALR` | Resolve in EX, redirect PC and flush IF/ID and ID/EX | 2 cycles nominally |
| Simultaneous stall and redirect | Redirect takes priority | — |

Register `x0` is never forwarded and never causes a stall.

## Design decisions

**Forwarding into ID, not EX.** Register operands are selected in decode and captured in ID/EX. This avoids forwarding multiplexers immediately before the ALU, but a dependent instruction must wait one cycle if its producer is still in EX. A load-use dependency also costs one cycle. The next microarchitectural improvement is EX-stage forwarding, with the goal of removing unnecessary ALU-dependency stalls.

**Combinational memory reads.** Load data can be forwarded in the same cycle it is read from data memory. A synchronous-read memory implementation, such as FPGA block RAM, would require revisiting this path and its timing.

**Control hazards.** Fetch proceeds sequentially until EX resolves a taken branch or jump. The two younger pipeline slots are flushed on redirection.

**Operand-aware hazard detection.** The control unit outputs `uses_rs1` and `uses_rs2`, so the stall logic compares only register fields actually read by the consumer. This avoids treating immediate bits as register dependencies. In the directed hazard program, this removed one stall, reducing execution from 25 cycles to 24.

**Illegal encodings.** Decode is default-deny: unsupported encodings are flagged illegal and cannot write registers, write memory or redirect the PC. The current design does not implement architectural traps.

**One retirement interface for both cores.** Each reports the instruction, PC, next PC, register write and memory write information. The checker compares architectural behavior without depending on the pipeline timing.

## Verification

### Flow

```text
Assembly (.s) -> Hex image -> CPU simulation -> Retirement trace -> diff_check.py
```

The RISC-V GNU tools assemble the test programs into instruction memory images. The simulated CPU emits retirement records such as:

```text
RETIRE pc=4 instr=1400113 next_pc=8 rd_we=1 rd=2 rd_data=14 mem_we=0 mem_mask=0 mem_addr=14 mem_data=0
```

[`verification/diff_check.py`](verification/diff_check.py) models architectural register and memory state independently. For each record it checks:

- PC and instruction encoding against the program image.
- Next PC and control-flow behavior.
- Register write enable, destination and value.
- Memory write enable, byte mask, address and data.
- Effective address of loads.
- Unknown (`X` or `Z`) values in relevant fields.
- Whether the trace reaches the terminal halt loop, rejecting incomplete traces.

### Testing the checker

[`verification/negative/`](verification/negative/) contains two clean traces that must pass and ten corrupted traces that must fail. The mutations exercise errors such as incorrect values, addresses, missing writes and truncated traces. The regression fails if any clean trace is rejected or any corrupted trace is accepted.

### Regression suite

| # | Test group | Checks |
| ---: | --- | --- |
| 1 | Control unit | 43 directed checks and 131,072 opcode/funct3/funct7 combinations |
| 2 | Immediate generator | 14 checks across immediate formats |
| 3 | Data memory | 7 checks of writes, byte enables and reads |
| 4 | Store formatter | 13 checks of store data and byte masks |
| 5 | Load formatter | 8 checks including sign extension and misalignment |
| 6 | Branch unit | 17 checks across six branch conditions |
| 7 | Single-cycle core: branches | 4 checks |
| 8 | Single-cycle core: full program | 35 checks of final register and memory state |
| 9 | Single-cycle core: reset | Architectural writes suppressed during reset |
| 10 | Single-cycle core: differential check | `cpu_tb` against the reference model |
| 11 | Checker negative tests | 2 clean and 10 corrupted traces |
| 12 | Pipelined core: differential check | `cpu_tb` against the reference model |
| 13 | Pipelined core: directed hazards | Back-to-back dependencies, store/load, load-use, and multiple writes to one register |

## Performance

Baseline cycle counts for the current ID-forwarding design, measured by the testbench from reset release through the first retirement of the terminal self-loop:

| Program | Instructions retired | Cycles | Stall cycles | CPI |
| --- | ---: | ---: | ---: | ---: |
| `cpu_tb` | 50 | 68 | 4 | 1.360 |
| `hazard_tb` | 17 | 24 | 4 | 1.412 |

These are small directed tests, not representative application benchmarks. Besides data stalls, the total cycle count includes pipeline startup, control-flow redirection and discarded illegal instructions. The counters make cycle-level changes observable independently of architectural correctness.

Reproduce the measurements after running the regression:

```sh
grep -E 'Cycles:|Instructions:|Stalls:|CPI:' \
    retire_pipe_trace.txt hazard_pipe_trace.txt
```

## Running the tests

Requirements:

- Icarus Verilog with SystemVerilog support (`-g2012`)
- Python 3
- GNU Make
- RISC-V GNU binutils with RV32I support

From the repository root, on macOS with the `riscv64-elf-` toolchain:

```sh
sh run_test.sh
```

On Ubuntu/Debian with the `riscv64-unknown-elf-` toolchain:

```sh
sudo apt-get install iverilog python3 make binutils-riscv64-unknown-elf
RISCV_PREFIX=riscv64-unknown-elf- make -B hex
RISCV_PREFIX=riscv64-unknown-elf- sh run_test.sh
```

The Makefile's `RISCV_PREFIX` variable selects the assembler, linker and object-copy tool prefix. The regression returns a nonzero exit status on failure and prints `REGRESSION PASSED` when successful.

## Repository layout

```text
cpu/            Single-cycle and pipelined cores; CPU-level testbenches
control/        Control unit and exhaustive decoder test
decode/        Field extraction and immediate generation
alu/            Arithmetic and logic unit
branch/         Branch comparison logic
regfile/        Register file
fetch/ pc/      Instruction fetch and program counter
imem/ dmem/     Instruction/data memory and load/store formatters
programs/asm/   Directed assembly test programs
verification/   Python reference model and checker tests
docs/           Architecture diagram
run_test.sh     Regression entry point
Makefile        Assembly-to-hex build rules
```

## Known limitations

- No `ECALL`, `EBREAK`, exceptions, interrupts or CSRs.
- Misaligned halfword and word accesses suppress the destination register or memory write rather than raising an exception. The Python model currently implements this suppression for `LH` only; other misaligned accesses are a known checker coverage gap.
- Instruction and data memories are 256 words each, with combinational reads.
- Simulation only; synthesis and timing analysis have not been performed.
- Directed tests only; randomized instruction generation and coverage measurement are not yet implemented.
- Standalone ALU and register-file testbenches are not included in the regression, although both modules are exercised by CPU-level tests.

## Roadmap

1. Extend misaligned-access modeling and directed tests to cover all supported access widths.
2. Move forwarding into EX and compare cycle counts against the current baseline.
3. Add randomized verification, coverage measurement and a committed fault-injection script.
4. Perform synthesis and timing analysis.
