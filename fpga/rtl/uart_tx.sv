// uart_tx.sv - 8N1 UART transmitter with valid/ready input.
/* verilator lint_off WIDTHEXPAND */  // cnt == <int param> compares are intentional
module uart_tx #(
    parameter int CLKS_PER_BIT = 868
) (
    input  logic       clk,
    input  logic       rst_n,
    input  logic       valid,
    output logic       ready,
    input  logic [7:0] data,
    output logic       tx
);
    logic [9:0] shreg;   // {stop, data[7:0], start}
    logic [3:0] bits_left;
    logic [$clog2(CLKS_PER_BIT)-1:0] cnt;

    assign ready = (bits_left == 0);

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            shreg     <= '1;
            bits_left <= '0;
            cnt       <= '0;
            tx        <= 1'b1;
        end else if (bits_left == 0) begin
            tx <= 1'b1;
            if (valid) begin
                shreg     <= {1'b1, data, 1'b0};
                bits_left <= 4'd10;
                cnt       <= '0;
            end
        end else begin
            tx <= shreg[0];
            if (cnt == CLKS_PER_BIT - 1) begin
                cnt       <= '0;
                shreg     <= {1'b1, shreg[9:1]};
                bits_left <= bits_left - 1'b1;
            end else begin
                cnt <= cnt + 1'b1;
            end
        end
    end
endmodule
