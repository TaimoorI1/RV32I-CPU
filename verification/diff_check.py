from dataclasses import dataclass
import sys


@dataclass
class RetireRecord:
    pc: int
    instr: int
    next_pc: int

    rd_we: bool
    rd: int
    rd_data: int

    mem_we: bool
    mem_mask: int
    mem_addr: int
    mem_data: int


def has_unknown(str):
    value = str.lower()
    if ("x" in value or "z" in value):
        return True
    else: 
        return False

def parse_retire_line(line):
    parts = line.split()

    fields = {}

    for field in parts[1:]:
        name, value = field.split("=")
        fields[name] = value

    rd_we_value = int(fields["rd_we"])
    mem_we_value = int(fields["mem_we"])

    if rd_we_value not in (0,1):
        print("ERROR: RD_WE IS NOT 0 OR 1")
        sys.exit(1)
    if mem_we_value not in (0,1):
        print("ERROR: MEM_WE IS NOT 0 OR 1")
        sys.exit(1)
    if rd_we_value and has_unknown(fields["rd_data"]):
        print("UNKNOWN RD_DATA", fields["pc"])
        sys.exit(1)


    instr = int(fields["instr"], 16)

    if mem_we_value and has_unknown(fields["mem_mask"]):
            print("UNKNOWN MEM_MASK", fields["pc"])
            sys.exit(1)

    if mem_we_value and has_unknown(fields["mem_data"]):
            print("UNKNOWN MEM_DATA", fields["pc"])
            sys.exit(1)

    if (mem_we_value or instr & 0x7F == 0x03) and has_unknown(fields["mem_addr"]):
            print("UNKNOWN MEM_ADDR", fields["pc"])
            sys.exit(1)
        

    record = RetireRecord(
        pc=int(fields["pc"], 16),
        instr=int(fields["instr"], 16),
        next_pc=int(fields["next_pc"], 16),

        rd_we=bool(rd_we_value),
        rd=int(fields["rd"], 16),
        rd_data=int(fields["rd_data"], 16) if (rd_we_value == 1) else 0,

        mem_we=bool(mem_we_value),
        mem_mask=int(fields["mem_mask"], 16) if mem_we_value else 0,
        mem_addr=int(fields["mem_addr"], 16) if (mem_we_value or instr & 0x7F == 0x03) else 0,
        mem_data=int(fields["mem_data"], 16) if mem_we_value else 0
    )

    return record

regs = [0] * 32
pc = 0
memory = {
    24: 0x01,
    25: 0x7F,
    26: 0xF2,
    27: 0x80,
}

program = {}
program_addr = 0

if len(sys.argv) != 3:
    print("usage: diff_check.py <program.hex> <trace.txt>")
    sys.exit(1)

with open(sys.argv[1]) as program_file:
    for token in program_file.read().split():

        if token.startswith("@"):
            program_addr = int(token[1:], 16)

        else:
            instruction = int(token, 16)
            program[program_addr] = instruction
            program_addr += 4

def signed32(value):
            if value & 0x80000000:
                return value - 0x100000000
            return value


completed = False

with open(sys.argv[2]) as trace_file:
    for line in trace_file:
        if not line.startswith("RETIRE "):
            continue

        record = parse_retire_line(line)

        while program.get(pc) == 0x000000FF:
            pc = (pc+4) & 0xFFFFFFFF

        if record.pc != pc:
            print("PC MISMATCH")
            print("expected:", hex(pc))
            print("actual:  ", hex(record.pc))
            sys.exit(1)

        expected_instr = program.get(pc)

        if expected_instr != record.instr:
            print("INSTRUCTION MISMATCH")
            print("pc:", hex(pc))
            print("expected:", hex(expected_instr))
            print("actual:", hex(record.instr))
            sys.exit(1)

        instr = record.instr
        opcode = instr & 0x7F
        rd = (instr >> 7) & 0x1F
        funct3 = (instr >> 12) & 0x7
        funct7 = (instr >> 25) & 0x7F
        rs1 = (instr >> 15) & 0x1F
        rs2 = (instr >> 20) & 0x1F

        raw_imm12 = (instr >> 20) & 0xFFF
        imm12 = raw_imm12

        imm_11_5 = (instr >> 25) & 0x7F
        imm_4_0 = (instr >> 7) & 0x1F
        store_imm = (imm_11_5 << 5) | imm_4_0

        branch_imm_12 = (instr >> 31) & 0x1
        branch_imm_11 = (instr >> 7) & 0x1
        branch_imm_10_5 = (instr >> 25) & 0x3F
        branch_imm_4_1 = (instr >> 8) & 0xF

        jal_imm_20 = (instr >> 31) & 0x1
        jal_imm_10_1 = (instr >> 21) & 0x3FF
        jal_imm_11 = (instr >> 20) & 0x1
        jal_imm_19_12 = (instr >> 12) & 0xFF

        branch_imm = (
            (branch_imm_12 << 12)
            | (branch_imm_11 << 11)
            | (branch_imm_10_5 << 5)
            | (branch_imm_4_1 << 1)
        )

        jal_imm = (
            (jal_imm_20 << 20)
            | (jal_imm_19_12 << 12)
            | (jal_imm_11 << 11)
            | (jal_imm_10_1 << 1)
        )

        if store_imm & 0x800:
            store_imm -= 0x1000

        if branch_imm & 0x1000:
            branch_imm -= 0x2000

        if jal_imm & 0x100000:
            jal_imm -= 0x200000

        shamt = raw_imm12 & 0x1F
        shift_type = (raw_imm12 >> 5) & 0x7F

        if imm12 & 0x800:
            imm12 -= 0x1000

        expected_next_pc = (pc + 4) & 0xFFFFFFFF
        expected_mem_we = False
        expected_rd_we = False


        if opcode == 0x13 and funct3 == 0x0:
            expected_rd_data = (regs[rs1] + imm12) & 0xFFFFFFFF
            instr_name = "ADDI"
            
        elif opcode == 0x33 and funct3 == 0x4 and funct7 == 0x00:
            expected_rd_data = (regs[rs1] ^ regs[rs2]) & 0xFFFFFFFF
            instr_name = "XOR"

        elif opcode == 0x33 and funct3 == 0x0 and funct7 == 0x00:
            expected_rd_data = (regs[rs1] + regs[rs2]) & 0xFFFFFFFF
            instr_name = "ADD"

        elif opcode == 0x33 and funct3 == 0x0 and funct7 == 0x20:
            expected_rd_data = (regs[rs1] - regs[rs2]) & 0xFFFFFFFF
            instr_name = "SUB"

        elif opcode == 0x33 and funct3 == 0x6 and funct7 == 0x00:
            expected_rd_data = (regs[rs1] | regs[rs2]) & 0xFFFFFFFF
            instr_name = "OR"

        elif opcode == 0x33 and funct3 == 0x7 and funct7 == 0x00:
            expected_rd_data = (regs[rs1] & regs[rs2]) & 0xFFFFFFFF
            instr_name = "AND"

        elif opcode == 0x33 and funct3 == 0x1 and funct7 == 0x00:
            shamt = regs[rs2] & 0x1F
            expected_rd_data = (regs[rs1] << shamt) & 0xFFFFFFFF
            instr_name = "SLL"
        
        elif opcode == 0x33 and funct3 == 0x2 and funct7 == 0x00:
            expected_rd_data = 1 if signed32(regs[rs1]) < signed32(regs[rs2]) else 0
            instr_name = "SLT"

        elif opcode == 0x33 and funct3 == 0x3 and funct7 == 0x00:
            expected_rd_data = 1 if regs[rs1] < regs[rs2] else 0
            instr_name = "SLTU"

        elif opcode == 0x33 and funct3 == 0x5 and funct7 == 0x00:
            shamt = regs[rs2] & 0x1F
            expected_rd_data = (regs[rs1] >> shamt) & 0xFFFFFFFF
            instr_name = "SRL"

        elif opcode == 0x33 and funct3 == 0x5 and funct7 == 0x20:
            shamt = regs[rs2] & 0x1F
            expected_rd_data = (signed32(regs[rs1]) >> shamt) & 0xFFFFFFFF
            instr_name = "SRA"

        elif opcode == 0x13 and funct3 == 0x5 and shift_type == 0x20:
            expected_rd_data = (signed32(regs[rs1]) >> shamt) & 0xFFFFFFFF
            instr_name = "SRAI"

        elif opcode == 0x23 and funct3 == 0x2:
            expected_mem_we = True
            expected_mem_mask = 0xF
            expected_mem_addr = (regs[rs1] + store_imm) & 0xFFFFFFFF
            expected_mem_data = regs[rs2]
            instr_name = "SW"

        elif opcode == 0x03 and funct3 == 0x2:
            expected_addr = (regs[rs1] + imm12) & 0xFFFFFFFF

            expected_rd_data = (
                memory.get(expected_addr, 0)
                | (memory.get(expected_addr + 1, 0) << 8)
                | (memory.get(expected_addr + 2, 0) << 16)
                | (memory.get(expected_addr + 3, 0) << 24)
            )

            expected_rd_data &= 0xFFFFFFFF
            instr_name = "LW" 

        elif opcode == 0x63:
            if funct3 == 0x0:
                branch_taken = regs[rs1] == regs[rs2]
                instr_name = "BEQ"

            elif funct3 == 0x1:
                branch_taken = regs[rs1] != regs[rs2]
                instr_name = "BNE"

            elif funct3 == 0x4:
                branch_taken = signed32(regs[rs1]) < signed32(regs[rs2])
                instr_name = "BLT"

            elif funct3 == 0x5:
                branch_taken = signed32(regs[rs1]) >= signed32(regs[rs2])
                instr_name = "BGE"

            elif funct3 == 0x6:
                branch_taken = regs[rs1] < regs[rs2]
                instr_name = "BLTU"

            elif funct3 == 0x7:
                branch_taken = regs[rs1] >= regs[rs2]
                instr_name = "BGEU"

            else:
                print("Unsupported branch:", hex(instr))
                sys.exit(1)

            if branch_taken:
                expected_next_pc = (pc + branch_imm) & 0xFFFFFFFF
            else:
                expected_next_pc = (pc + 4) & 0xFFFFFFFF

        elif opcode == 0x6F:
            expected_rd_data = (pc + 4) & 0xFFFFFFFF
            expected_next_pc = (pc + jal_imm) & 0xFFFFFFFF
            instr_name = "JAL"

        elif opcode == 0x67 and funct3 == 0x0:
            expected_rd_data = (pc + 4) & 0xFFFFFFFF
            expected_next_pc = (regs[rs1] + imm12) & 0xFFFFFFFF
            expected_next_pc &= ~1
            instr_name = "JALR"

        elif opcode == 0x37:
            imm20 = (instr >> 12) & 0xFFFFF
            expected_rd_data = (imm20 << 12) & 0xFFFFFFFF
            instr_name = "LUI"

        elif opcode == 0x17:
            imm20 = (instr >> 12) & 0xFFFFF
            expected_rd_data = (pc + (imm20 << 12)) & 0xFFFFFFFF
            instr_name = "AUIPC"

        elif opcode == 0x13 and funct3 == 0x7:
            expected_rd_data = (regs[rs1] & imm12) & 0xFFFFFFFF
            instr_name = "ANDI"

        elif opcode == 0x13 and funct3 == 0x6:
            expected_rd_data = (regs[rs1] | imm12) & 0xFFFFFFFF
            instr_name = "ORI"

        elif opcode == 0x13 and funct3 == 0x4:
            expected_rd_data = (regs[rs1] ^ imm12) & 0xFFFFFFFF
            instr_name = "XORI"

        elif opcode == 0x13 and funct3 == 0x2:
            if signed32(regs[rs1]) < imm12:
                expected_rd_data = 1
            else:
                expected_rd_data = 0
            instr_name = "SLTI"

        elif opcode == 0x13 and funct3 == 0x3:
            imm12_unsigned = imm12 & 0xFFFFFFFF
            expected_rd_data = 1 if regs[rs1] < imm12_unsigned else 0
            instr_name = "SLTIU"

        elif opcode == 0x13 and funct3 == 0x1 and shift_type == 0x00:
            expected_rd_data = (regs[rs1] << shamt) & 0xFFFFFFFF
            instr_name = "SLLI"

        elif opcode == 0x13 and funct3 == 0x5 and shift_type == 0x00:
            expected_rd_data = (regs[rs1] >> shamt) & 0xFFFFFFFF
            instr_name = "SRLI"

        elif opcode == 0x23 and funct3 == 0x0:
            expected_mem_we = True
            expected_mem_addr = (regs[rs1] + store_imm) & 0xFFFFFFFF
            lane = expected_mem_addr & 0x3
            expected_mem_mask = 1 << lane
            byte = regs[rs2] & 0xFF
            expected_mem_data = byte << (lane * 8)
            instr_name = "SB"

        elif opcode == 0x23 and funct3 == 0x1:
            expected_mem_we = True
            expected_mem_addr = (regs[rs1] + store_imm) & 0xFFFFFFFF
            lane = expected_mem_addr & 0x3
            expected_mem_mask = 0x3 << lane
            halfword = regs[rs2] & 0xFFFF
            expected_mem_data = halfword << (lane * 8)
            instr_name = "SH"

        elif opcode == 0x03 and funct3 == 0x0:
            expected_addr = (regs[rs1] + imm12) & 0xFFFFFFFF
            byte = memory.get(expected_addr, 0)
            if byte & 0x80:
                expected_rd_data = (byte - 0x100) & 0xFFFFFFFF
            else:
                expected_rd_data = byte
            instr_name = "LB"

        elif opcode == 0x03 and funct3 == 0x1:
            expected_addr = (regs[rs1] + imm12) & 0xFFFFFFFF

            if expected_addr & 0x1:
                expected_rd_we = False
                instr_name = "LH_MISALIGNED"

            else: 
                low_byte = memory.get(expected_addr, 0)
                high_byte = memory.get(expected_addr + 1, 0)

                halfword = low_byte | (high_byte << 8)

                if halfword & 0x8000:
                    expected_rd_data = (halfword - 0x10000) & 0xFFFFFFFF
                else:
                    expected_rd_data = halfword
                instr_name = "LH"

        elif opcode == 0x03 and funct3 == 0x4:
            expected_addr = (regs[rs1] + imm12) & 0xFFFFFFFF
            expected_rd_data = memory.get(expected_addr, 0)
            instr_name = "LBU"

        elif opcode == 0x03 and funct3 == 0x5:
            expected_addr = (regs[rs1] + imm12) & 0xFFFFFFFF

            low_byte = memory.get(expected_addr, 0)
            high_byte = memory.get(expected_addr + 1, 0)

            expected_rd_data = low_byte | (high_byte << 8)

            instr_name = "LHU"

        elif opcode == 0x0F and funct3 == 0:
            instr_name = "FENCE"
    
        else:
            print("Unsupported instruction:", hex(instr))
            sys.exit(1)


        rd_writing_instructions = {
            "ADD",
            "ADDI",
            "SUB",
            "AND",
            "ANDI",
            "OR",
            "ORI",
            "XOR",
            "XORI",
            "SLT",
            "SLTI",
            "SLTU",
            "SLTIU",
            "SLL",
            "SLLI",
            "SRL",
            "SRLI",
            "SRA",
            "SRAI",
            "LB",
            "LBU",
            "LH",
            "LHU",
            "LW",
            "LUI",
            "AUIPC",
            "JAL",
            "JALR"
        }

        if instr_name in rd_writing_instructions:
            expected_rd_we = (rd != 0)

        if opcode == 0x03 and expected_addr != record.mem_addr:
            print("ADDR MISMATCH")
            print("expected:", hex(expected_addr))
            print("actual:  ", hex(record.mem_addr))
            sys.exit(1)

        if expected_next_pc != record.next_pc:
            print("NEXT_PC MISMATCH")
            print("instruction:", instr_name)
            print("pc:      ", hex(record.pc))
            print("expected:", hex(expected_next_pc))
            print("actual:  ", hex(record.next_pc))
            sys.exit(1)

        if expected_mem_we != record.mem_we:
            print("MEM_WE MISMATCH")
            print("expected:", hex(expected_mem_we))
            print("actual:  ", hex(record.mem_we))
            sys.exit(1)

        if expected_rd_we != record.rd_we:
            print("RD_WE MISMATCH")
            print("instruction", instr_name)
            print("expected:", hex(expected_rd_we))
            print("actual:  ", hex(record.rd_we))
            sys.exit(1)

        if (expected_rd_we):
            if rd != record.rd:
                print("RD MISMATCH")
                print("instruction:", instr_name)
                print("expected: ", rd)
                print("actual:", record.rd)
                sys.exit(1)

            if expected_rd_data != record.rd_data:
                print("RD_DATA MISMATCH")
                print("instruction:", instr_name)
                print("expected: ", expected_rd_data)
                print("actual:", record.rd_data)
                sys.exit(1)

        if record.next_pc == record.pc:
            completed = True

        if instr_name == "SW" or instr_name == "SB" or instr_name == "SH":
            if expected_mem_we != record.mem_we:
                print("MEM_WE MISMATCH")
                print("expected:", expected_mem_we)
                print("actual:  ", record.mem_we)
                sys.exit(1)

            if expected_mem_mask != record.mem_mask:
                print("MEM_MASK MISMATCH")
                print("expected:", hex(expected_mem_mask))
                print("actual:  ", hex(record.mem_mask))
                sys.exit(1)

            if expected_mem_addr != record.mem_addr:
                print("MEM_ADDR MISMATCH")
                print("expected:", hex(expected_mem_addr))
                print("actual:  ", hex(record.mem_addr))
                sys.exit(1)

            if expected_mem_data != record.mem_data:
                print("MEM_DATA MISMATCH")
                print("expected:", hex(expected_mem_data))
                print("actual:  ", hex(record.mem_data))
                sys.exit(1)
            
            if record.rd_we:
                print("RD_WE MISMATCH")
                print("instruction:", instr_name)
                print("pc:", hex(record.pc) )
                print("expected: False")
                print("actual:", record.rd_we)
                sys.exit(1)

            base_addr = expected_mem_addr & ~0x3

            for lane in range(4):
                if expected_mem_mask & (1 << lane):
                    byte_value = (expected_mem_data >> (lane * 8)) & 0xFF
                    memory[base_addr + lane] = byte_value

        elif opcode == 0x63:
            if record.rd_we:
                print("RD_WE MISMATCH")
                print("instruction:", instr_name)
                print("pc:", hex(record.pc) )
                print("expected: False")
                print("actual:", record.rd_we)
                sys.exit(1)
            if record.mem_we:
                print("MEM_WE MISMATCH")
                print("instruction:", instr_name)
                print("pc:", hex(record.pc) )
                print("expected: False")
                print("actual:", record.mem_we)
                sys.exit(1)

        elif instr_name == "JAL" or instr_name == "JALR":
            expected_rd_we = (rd != 0)

            if record.rd_we != expected_rd_we:
                print("RD_WE MISMATCH")
                print("expected:", expected_rd_we)
                print("actual:  ", record.rd_we)
                sys.exit(1)

            if expected_rd_we and record.rd != rd:
                print("RD MISMATCH")
                print("expected:", rd)
                print("actual:  ", record.rd)
                sys.exit(1)

            if expected_rd_we and expected_rd_data != record.rd_data:
                print("RD_DATA MISMATCH")
                print("expected:", hex(expected_rd_data))
                print("actual:  ", hex(record.rd_data))
                sys.exit(1)

            if expected_next_pc != record.next_pc:
                print("NEXT_PC MISMATCH")
                print("expected:", hex(expected_next_pc))
                print("actual:  ", hex(record.next_pc))
                sys.exit(1)

            if rd != 0:
                regs[rd] = expected_rd_data

        elif instr_name == "LH_MISALIGNED":
            if record.rd_we:
                print("RD_WE MISMATCH")
                print("instruction:", instr_name)
                print("expected: False")
                print("actual:  ", record.rd_we)
                sys.exit(1)

        elif instr_name == "FENCE":
            if record.rd_we:
                print("RD_WE MISMATCH")
                print("instruction:", instr_name)
                print("expected: False")
                print("actual:  ", record.rd_we)
                sys.exit(1)

            if record.mem_we:
                print("MEM_WE MISMATCH")
                print("instruction:", instr_name)
                print("expected: False")
                print("actual:  ", record.mem_we)
                sys.exit(1)
                
        else:
            expected_rd_we = (rd != 0)

            if record.rd_we != expected_rd_we:
                print("RD_WE MISMATCH")
                print("expected:", expected_rd_we)
                print("actual:  ", record.rd_we)
                sys.exit(1)

            if expected_rd_we and record.rd != rd:
                print("RD MISMATCH")
                print("expected:", rd)
                print("actual:  ", record.rd)
                sys.exit(1)

            if expected_rd_we and expected_rd_data != record.rd_data:
                print("RD_DATA MISMATCH")
                print("expected:", hex(expected_rd_data))
                print("actual:  ", hex(record.rd_data))
                sys.exit(1)

            if rd != 0:
                regs[rd] = expected_rd_data

        
        pc = expected_next_pc
        print(instr_name, "passed:", hex(instr))

if not completed:
    print("INCOMPLETE TRACE: terminal halt was never reached")
    sys.exit(1)





