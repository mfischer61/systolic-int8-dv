// uart_rx.sv - 8N1 UART receiver, samples mid-bit.
/* verilator lint_off WIDTHEXPAND */  // cnt == <int param> compares are intentional
module uart_rx #(
    parameter int CLKS_PER_BIT = 868   // 100 MHz / 115200
) (
    input  logic       clk,
    input  logic       rst_n,
    input  logic       rx,
    output logic       valid,   // 1-cycle pulse
    output logic [7:0] data
);
    typedef enum logic [1:0] {IDLE, START, DATA, STOP} state_t;
    state_t state;

    logic rx_s1, rx_s;                 // 2-flop synchronizer
    logic [$clog2(CLKS_PER_BIT)-1:0] cnt;
    logic [2:0] bit_idx;

    always_ff @(posedge clk) begin
        rx_s1 <= rx;
        rx_s  <= rx_s1;
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state   <= IDLE;
            cnt     <= '0;
            bit_idx <= '0;
            valid   <= 1'b0;
            data    <= '0;
        end else begin
            valid <= 1'b0;
            case (state)
                IDLE: if (!rx_s) begin
                    state <= START;
                    cnt   <= '0;
                end
                START: if (cnt == CLKS_PER_BIT/2 - 1) begin
                    cnt   <= '0;
                    state <= rx_s ? IDLE : DATA;  // false start -> back to idle
                    bit_idx <= '0;
                end else cnt <= cnt + 1'b1;
                DATA: if (cnt == CLKS_PER_BIT - 1) begin
                    cnt <= '0;
                    data[bit_idx] <= rx_s;
                    if (bit_idx == 3'd7) state <= STOP;
                    else bit_idx <= bit_idx + 1'b1;
                end else cnt <= cnt + 1'b1;
                STOP: if (cnt == CLKS_PER_BIT - 1) begin
                    cnt   <= '0;
                    state <= IDLE;
                    valid <= rx_s;                // drop frames with a bad stop bit
                end else cnt <= cnt + 1'b1;
                default: state <= IDLE;
            endcase
        end
    end
endmodule
