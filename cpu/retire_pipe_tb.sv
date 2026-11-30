module retire_pipe_tb;

    reg clk;
    reg reset;
    wire illegal;

    wire        retire_valid;
    wire [31:0] retire_pc;
    wire [31:0] retire_instr;

    wire        retire_rd_we;
    wire [4:0]  retire_rd_addr;
    wire [31:0] retire_rd_data;

    wire        retire_mem_we;
    wire [3:0]  retire_mem_wmask;
    wire [31:0] retire_mem_addr;
    wire [31:0] retire_mem_wdata;

    wire [31:0] retire_next_pc;

    integer cycle_count;
    integer retire_count;
    integer stall_count;
    reg completed;
    string program_path;

    cpu_pipe dut (
        .clk(clk),
        .reset(reset),
        .illegal(illegal),

        .retire_valid(retire_valid),
        .retire_pc(retire_pc),
        .retire_instr(retire_instr),

        .retire_rd_we(retire_rd_we),
        .retire_rd_addr(retire_rd_addr),
        .retire_rd_data(retire_rd_data),

        .retire_mem_we(retire_mem_we),
        .retire_mem_wmask(retire_mem_wmask),
        .retire_mem_addr(retire_mem_addr),
        .retire_mem_wdata(retire_mem_wdata),

        .retire_next_pc(retire_next_pc)
    );

    initial clk = 0;
    always #5 clk = ~clk;

    initial begin
        reset = 1;

        cycle_count = '0;
        retire_count = '0;
        stall_count = '0;
        completed = '0;

        dut.dmem_inst.storage[6] = 32'h80F27F01;
        if (!$value$plusargs("program=%s", program_path))
            $fatal(1, "No program specified");

        $readmemh(program_path, dut.fetch_inst.imem_inst.mem);

        @(posedge clk);
        #1 reset = 0;

        repeat (100) @(posedge clk);

        $finish;

    end

    always @(negedge clk) begin
            if (retire_valid) begin
                $display(
                    "RETIRE pc=%0h instr=%0h next_pc=%0h rd_we=%0b rd=%0h rd_data=%0h mem_we=%0b mem_mask=%0h mem_addr=%0h mem_data=%0h", 
                    retire_pc, 
                    retire_instr, 
                    retire_next_pc, 
                    retire_rd_we, 
                    retire_rd_addr,
                    retire_rd_data,
                    retire_mem_we,
                    retire_mem_wmask,
                    retire_mem_addr,
                    retire_mem_wdata
                );

                if (retire_valid && !completed) retire_count = retire_count + 1;
                if (!completed && retire_pc == retire_next_pc) begin
                    completed = 1;

                    $display("Cycles: %0d", cycle_count);
                    $display("Instructions: %0d", retire_count);
                    $display("Stalls: %0d", stall_count);
                    $display("CPI: %0.3f", $itor(cycle_count) / $itor(retire_count));

                end     
                
            end
    end

    always @(posedge clk) begin
        if (reset != 1 && completed != 1) begin
            cycle_count = cycle_count + 1;
            if (dut.stall) stall_count = stall_count + 1;
        end
    end

endmodule