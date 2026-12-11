// systolic_array.sv - N x N weight-stationary INT8 systolic array.
//
// Computes one output row per input row:  y[m][j] = sum_k a[m][k] * W[k][j]
//
// Dataflow
//   PE[k][j] holds W[k][j].
//   Activation a[m][k] enters row k from the left, skewed by k cycles,
//   and moves right one PE per cycle.
//   Partial sums move down one PE per cycle; column j leaves the bottom
//   and is de-skewed by (N-1-j) cycles so a full row comes out together.
//   Latency: 2N-1 enabled cycles from input handshake to y_valid.
//
// Interfaces (valid/ready, AXI-Stream style)
//   w_*  : load the full N x N weight matrix in one beat.
//          w_ready waits until no rows are in flight, so a reload never
//          corrupts results. While w_valid is high, a_ready is held low
//          so the pipeline drains first.
//   a_*  : one row of A per beat.
//   y_*  : one row of results per beat.
//
// Packing (little-endian element order)
//   w_data[(k*N+j)*DW +: DW] = W[k][j]
//   a_data[k*DW +: DW]       = a[m][k]
//   y_data[j*AW +: AW]       = y[m][j]
//
// Reset: synchronous, active low (lets Vivado pack the MAC into DSP48s).
//
// Flow control: one global enable. Everything advances when the output
// register is empty or being read (en = !y_valid || y_ready).

module systolic_array #(
    parameter int N  = 4,
    parameter int DW = 8,
    parameter int AW = 32
) (
    input  logic               clk,
    input  logic               rst_n,

    input  logic               w_valid,
    output logic               w_ready,
    input  logic [N*N*DW-1:0]  w_data,

    input  logic               a_valid,
    output logic               a_ready,
    input  logic [N*DW-1:0]    a_data,

    output logic               y_valid,
    input  logic               y_ready,
    output logic [N*AW-1:0]    y_data
);

    localparam int LAT = 2*N - 1;

    // ------------------------------------------------------------------
    // Control
    // ------------------------------------------------------------------
    logic [LAT-1:0] vld;        // valid bit travelling with each row
    logic           en;
    logic           a_fire;
    logic           w_fire;

    assign en      = !vld[LAT-1] || y_ready;
    assign w_ready = (vld == '0);
    assign a_ready = en && !w_valid;
    assign a_fire  = a_valid && a_ready;
    assign w_fire  = w_valid && w_ready;

    always_ff @(posedge clk) begin
        if (!rst_n)  vld <= '0;
        else if (en) vld <= {vld[LAT-2:0], a_fire};
    end

    assign y_valid = vld[LAT-1];

    // ------------------------------------------------------------------
    // Input skew: row k is delayed k cycles. Bubbles inject zeros.
    // ------------------------------------------------------------------
    logic signed [DW-1:0] a_row_in [N];   // left edge of each array row

    genvar k, j;
    generate
        for (k = 0; k < N; k++) begin : g_skew
            logic signed [DW-1:0] a_raw;
            assign a_raw = a_fire ? $signed(a_data[k*DW +: DW]) : '0;

            if (k == 0) begin : g_k0
                assign a_row_in[k] = a_raw;
            end else begin : g_kn
                logic signed [DW-1:0] sr [k];
                always_ff @(posedge clk) begin
                    if (!rst_n) begin
                        for (int i = 0; i < k; i++) sr[i] <= '0;
                    end else if (en) begin
                        sr[0] <= a_raw;
                        for (int i = 1; i < k; i++) sr[i] <= sr[i-1];
                    end
                end
                assign a_row_in[k] = sr[k-1];
            end
        end
    endgenerate

    // ------------------------------------------------------------------
    // PE grid
    // ------------------------------------------------------------------
    logic signed [DW-1:0] a_h [N][N+1];   // horizontal activation wires
    logic signed [AW-1:0] p_v [N+1][N];   // vertical partial-sum wires

    generate
        for (k = 0; k < N; k++) begin : g_row
            assign a_h[k][0] = a_row_in[k];
            for (j = 0; j < N; j++) begin : g_col
                if (k == 0) begin : g_top
                    assign p_v[0][j] = '0;
                end
                pe #(.DW(DW), .AW(AW)) u_pe (
                    .clk      (clk),
                    .rst_n    (rst_n),
                    .en       (en),
                    .w_load   (w_fire),
                    .w_in     ($signed(w_data[(k*N+j)*DW +: DW])),
                    .a_in     (a_h[k][j]),
                    .psum_in  (p_v[k][j]),
                    .a_out    (a_h[k][j+1]),
                    .psum_out (p_v[k+1][j])
                );
            end
        end
    endgenerate

    // ------------------------------------------------------------------
    // Output de-skew: column j is delayed (N-1-j) cycles.
    // ------------------------------------------------------------------
    generate
        for (j = 0; j < N; j++) begin : g_deskew
            localparam int D = N - 1 - j;
            if (D == 0) begin : g_d0
                assign y_data[j*AW +: AW] = p_v[N][j];
            end else begin : g_dn
                logic signed [AW-1:0] sr [D];
                always_ff @(posedge clk) begin
                    if (!rst_n) begin
                        for (int i = 0; i < D; i++) sr[i] <= '0;
                    end else if (en) begin
                        sr[0] <= p_v[N][j];
                        for (int i = 1; i < D; i++) sr[i] <= sr[i-1];
                    end
                end
                assign y_data[j*AW +: AW] = sr[D-1];
            end
        end
    endgenerate

    // ------------------------------------------------------------------
    // Assertions (simulation only)
    // ------------------------------------------------------------------
`ifndef SYNTHESIS
    // A stalled output must hold its data until it is taken.
    a_y_stable: assert property (@(posedge clk) disable iff (!rst_n)
        (y_valid && !y_ready) |=> (y_valid && $stable(y_data)))
        else $error("y_data changed while stalled");

    // Never accept a row and a weight reload in the same cycle.
    a_no_overlap: assert property (@(posedge clk) disable iff (!rst_n)
        !(a_fire && w_fire))
        else $error("row and weight load accepted together");

    // Weights only load with an empty pipeline.
    a_w_empty: assert property (@(posedge clk) disable iff (!rst_n)
        w_fire |-> (vld == '0))
        else $error("weight load with rows in flight");
`endif

endmodule
