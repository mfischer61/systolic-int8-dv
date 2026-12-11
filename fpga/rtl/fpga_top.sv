// fpga_top.sv - Arty A7-100T wrapper: UART <-> 4x4 systolic array.
/* verilator lint_off WIDTHEXPAND */  // cnt == <int param> compares are intentional
//
// Protocol (host -> board), every frame starts with sync byte 0xA5:
//   A5 01 <16 bytes W, row-major k then j>   -> board replies 01   (weights loaded)
//   A5 02 <4 bytes a[0..3]>                  -> board replies 16 bytes:
//                                               y[0..3], int32 little-endian
//   A5 03                                    -> board replies 5A   (ping)
// An unknown command or a byte other than A5 when a frame should start
// sets the sticky error LED (LD7 / led[3]) until reset.
//
// LEDs: led[0] heartbeat, led[1] weights loaded, led[2] busy, led[3] error.

module fpga_top #(
    parameter int CLK_HZ = 100_000_000,
    parameter int BAUD   = 115_200
) (
    input  logic       CLK100MHZ,
    input  logic       ck_rst,        // red RESET button, active low
    input  logic       uart_txd_in,   // host -> FPGA
    output logic       uart_rxd_out,  // FPGA -> host
    output logic [3:0] led
);
    localparam int CPB = CLK_HZ / BAUD;
    localparam int N = 4, DW = 8, AW = 32;

    logic clk;
    assign clk = CLK100MHZ;

    // ------------------------------------------------ reset synchronizer
    logic [2:0] rst_sr;
    logic       rst_n;
    always_ff @(posedge clk) rst_sr <= {rst_sr[1:0], ck_rst};
    assign rst_n = rst_sr[2];

    // ------------------------------------------------ UART
    logic       rx_valid;
    logic [7:0] rx_data;
    logic       tx_valid, tx_ready;
    logic [7:0] tx_data;

    uart_rx #(.CLKS_PER_BIT(CPB)) u_rx (
        .clk(clk), .rst_n(rst_n), .rx(uart_txd_in),
        .valid(rx_valid), .data(rx_data));

    uart_tx #(.CLKS_PER_BIT(CPB)) u_tx (
        .clk(clk), .rst_n(rst_n), .valid(tx_valid), .ready(tx_ready),
        .data(tx_data), .tx(uart_rxd_out));

    // ------------------------------------------------ array
    logic                w_valid, w_ready;
    logic [N*N*DW-1:0]   w_buf;
    logic                a_valid, a_ready;
    logic [N*DW-1:0]     a_buf;
    logic                y_valid, y_ready;
    logic [N*AW-1:0]     y_data, y_buf;

    systolic_array #(.N(N), .DW(DW), .AW(AW)) u_sa (
        .clk(clk), .rst_n(rst_n),
        .w_valid(w_valid), .w_ready(w_ready), .w_data(w_buf),
        .a_valid(a_valid), .a_ready(a_ready), .a_data(a_buf),
        .y_valid(y_valid), .y_ready(y_ready), .y_data(y_data));

    // ------------------------------------------------ command FSM
    typedef enum logic [3:0] {
        S_SYNC, S_CMD, S_RX_W, S_LOAD_W, S_RX_A, S_SEND_A, S_WAIT_Y,
        S_TX_Y, S_TX_BYTE
    } state_t;
    state_t state;

    logic [4:0] cnt;          // byte counter
    logic [7:0] reply;        // single-byte reply
    logic       w_loaded, err;

    assign w_valid  = (state == S_LOAD_W);
    assign a_valid  = (state == S_SEND_A);
    assign y_ready  = (state == S_WAIT_Y);
    assign tx_valid = (state == S_TX_Y) || (state == S_TX_BYTE);
    assign tx_data  = (state == S_TX_Y) ? y_buf[cnt*8 +: 8] : reply;

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            state    <= S_SYNC;
            cnt      <= '0;
            reply    <= '0;
            w_buf    <= '0;
            a_buf    <= '0;
            y_buf    <= '0;
            w_loaded <= 1'b0;
            err      <= 1'b0;
        end else begin
            case (state)
                S_SYNC: if (rx_valid) begin
                    if (rx_data == 8'hA5) state <= S_CMD;
                    else                  err   <= 1'b1;
                end
                S_CMD: if (rx_valid) begin
                    cnt <= '0;
                    case (rx_data)
                        8'h01: state <= S_RX_W;
                        8'h02: state <= S_RX_A;
                        8'h03: begin reply <= 8'h5A; state <= S_TX_BYTE; end
                        default: begin err <= 1'b1; state <= S_SYNC; end
                    endcase
                end
                S_RX_W: if (rx_valid) begin
                    w_buf[cnt*8 +: 8] <= rx_data;
                    if (cnt == N*N-1) state <= S_LOAD_W;
                    else cnt <= cnt + 1'b1;
                end
                S_LOAD_W: if (w_ready) begin
                    w_loaded <= 1'b1;
                    reply    <= 8'h01;
                    state    <= S_TX_BYTE;
                end
                S_RX_A: if (rx_valid) begin
                    a_buf[cnt*8 +: 8] <= rx_data;
                    if (cnt == N-1) state <= S_SEND_A;
                    else cnt <= cnt + 1'b1;
                end
                S_SEND_A: if (a_ready) state <= S_WAIT_Y;
                S_WAIT_Y: if (y_valid) begin
                    y_buf <= y_data;
                    cnt   <= '0;
                    state <= S_TX_Y;
                end
                S_TX_Y: if (tx_ready) begin
                    if (cnt == N*AW/8-1) state <= S_SYNC;
                    else cnt <= cnt + 1'b1;
                end
                S_TX_BYTE: if (tx_ready) state <= S_SYNC;
                default: state <= S_SYNC;
            endcase
        end
    end

    // ------------------------------------------------ LEDs
    logic [26:0] hb;
    always_ff @(posedge clk) hb <= hb + 1'b1;

    assign led[0] = hb[26];
    assign led[1] = w_loaded;
    assign led[2] = (state != S_SYNC);
    assign led[3] = err;

endmodule
