// pe.sv - one weight-stationary processing element.
//
// Holds one signed INT8 weight. Each enabled cycle it:
//   - forwards the activation to the PE on its right
//   - adds a_in * w to the partial sum from above and passes it down
//
// All registers advance only when en is high (global pipeline stall).
// Synchronous active-low reset, so Vivado can map the MAC to a DSP48.

module pe #(
    parameter int DW = 8,   // activation / weight width
    parameter int AW = 32   // accumulator width
) (
    input  logic                 clk,
    input  logic                 rst_n,
    input  logic                 en,
    input  logic                 w_load,
    input  logic signed [DW-1:0] w_in,
    input  logic signed [DW-1:0] a_in,
    input  logic signed [AW-1:0] psum_in,
    output logic signed [DW-1:0] a_out,
    output logic signed [AW-1:0] psum_out
);

    logic signed [DW-1:0]   w_q;
    logic signed [2*DW-1:0] prod;

    assign prod = a_in * w_q;  // signed x signed

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            w_q <= '0;
        end else if (w_load) begin
            w_q <= w_in;
        end
    end

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            a_out    <= '0;
            psum_out <= '0;
        end else if (en) begin
            a_out    <= a_in;
            // sign-extend the product, then add; overflow wraps (2's complement)
            psum_out <= psum_in + AW'(prod);
        end
    end

endmodule
