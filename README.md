# systolic-int8-dv

A 4x4 INT8 weight-stationary systolic array in SystemVerilog, verified with
a pyuvm testbench against a Python golden model, and built for a Digilent
Arty A7-100T with a UART link to a host PC.

The point of the project is the verification: constrained-random stimulus,
a self-checking scoreboard, functional and line coverage, SVA, and CI on
every push, plus a board demo that checks the hardware with the same model.

## Why a systolic array

Matrix multiply is most of the work in a transformer, and dedicated AI
chips (TPUs, transformer ASICs) build it from grids of multiply-accumulate
units that pass data to their neighbours instead of going back to memory.
This is that idea at 4x4 scale, small enough to verify completely.

## Architecture

```
            a[m][0] ─►[PE00]─►[PE01]─►[PE02]─►[PE03]
                         │       │       │       │
  a[m][1] ─►(1 reg)──►[PE10]─►[PE11]─►[PE12]─►[PE13]
                         │       │       │       │
  a[m][2] ─►(2 regs)─►[PE20]─►[PE21]─►[PE22]─►[PE23]
                         │       │       │       │
  a[m][3] ─►(3 regs)─►[PE30]─►[PE31]─►[PE32]─►[PE33]
                         │       │       │       │
                     (3 regs) (2 regs) (1 reg)   │
                         ▼       ▼       ▼       ▼
                       y[m][0] y[m][1] y[m][2] y[m][3]
```

- **Weight-stationary:** PE[k][j] holds W[k][j]. Activations move right,
  partial sums move down.
- **Math:** signed INT8 × INT8 into a 32-bit accumulator (wraps on overflow;
  at K=4 the largest sum is 65,536, so it cannot overflow).
- **Throughput:** one output row per clock once the pipeline is full.
- **Latency:** 2N−1 = 7 cycles from input handshake to `y_valid`.
- **Flow control:** valid/ready on all three ports, one global stall
  enable. A weight reload waits for the pipeline to drain, so in-flight
  rows always finish with the weights they started with.

| Port | Width | Meaning |
|---|---|---|
| `w_valid/w_ready/w_data` | 128 | full 4x4 weight matrix, `W[k][j]` at bits `(4k+j)*8` |
| `a_valid/a_ready/a_data` | 32 | one row of A, `a[k]` at bits `8k` |
| `y_valid/y_ready/y_data` | 128 | one result row, `y[j]` at bits `32j` |

## Verification

```
test ── env ─┬─ sequencer ─► driver ──────────────► DUT ──► out_monitor ─┐
             ├─ ready_driver (random backpressure) ─┘ │                    │
             ├─ in_monitor ◄──────────────────────────┘                    │
             │      ├─► scoreboard (golden model: model/gemm.py) ◄─────────┤
             │      └─► coverage ◄─────────────────────────────────────────┘
```

| Test | What it does |
|---|---|
| `DirectedTest` | identity, zeros, ±128/127 extremes, single non-zero weight in all 16 positions, single non-zero activation per lane, 20-row burst, reuse weights without reload |
| `RandomTest` | 300 jobs: random M (1–24 rows), corner-biased INT8 values, random idle gaps |
| `BackpressureTest` | same, with `y_ready` low 40% of cycles, including 5–8 cycle stalls |
| `ResetTest` | reset in the middle of traffic three times, then keep going |
| `CoverageClosure` | top-up, then fails unless functional coverage is 100% |

**Assertions (SVA):** output holds while stalled; never accept a row and a
weight load together; weights only load with an empty pipeline.

**Functional coverage** (cocotb-coverage): activation and weight value bins
(−128, −1, 0, 1, 127, other negative, other positive), sign cross
(3×3), output stall length (0, 1, 2–4, 5+), and events: back-to-back
rows, idle gaps, 16+ row bursts, reload after traffic, reload that had to
wait for drain, reset with rows in flight.

**Checking the checker:** three injected RTL bugs, all caught:

| Injected bug | Caught by |
|---|---|
| product not sign-extended | scoreboard mismatch, all 5 tests fail |
| de-skew registers ignore stall | `a_y_stable` assertion |
| weights load with rows in flight | `a_w_empty` assertion |

### Results (seed 1)

| Metric | Result |
|---|---|
| Tests | 5/5 pass (seeds 1, 2, 3, 7) |
| Rows checked | ~2,000 per regression |
| Functional coverage | 100% |
| Line coverage (rtl/) | 100% |

## FPGA

| Item | Value |
|---|---|
| Board | Arty A7-100T (XC7A100TCSG324-1) |
| Clock | 100 MHz |
| LUTs / FFs / DSP48 | _TODO after `vivado -mode batch -source fpga/build.tcl`_ |
| WNS | _TODO_ |

UART protocol (115200 8N1), every frame starts with `A5`:

| Host sends | Board replies |
|---|---|
| `A5 01` + 16 weight bytes | `01` |
| `A5 02` + 4 activation bytes | 16 bytes: 4 × int32 little-endian |
| `A5 03` | `5A` (ping) |

LEDs: LD4 heartbeat, LD5 weights loaded, LD6 busy, LD7 protocol error.

The wrapper is simulated end-to-end too (`make top`): bit-banged UART
frames in, result bytes checked against the golden model.

## Run it

```bash
./scripts/setup_wsl.sh            # once: Verilator 5.040 + Python deps
source .venv/bin/activate
make test                         # model + PE + array + UART wrapper
make cov                          # + line coverage report, fails < 90%
make waves                        # tb/dump.fst for GTKWave / Surfer
make array SEED=42                # reproduce a seed
```

Board (Windows, Vivado ML Standard):

```bash
cd fpga
vivado -mode batch -source build.tcl     # synth, P&R, reports, bitstream
vivado -mode batch -source program.tcl   # program over USB
python ../host/run.py --port COM5        # random matrices, live check
```

## Layout

```
rtl/        pe.sv, systolic_array.sv
model/      gemm.py (golden model + bit packing), pytest checks
tb/         pyuvm env, sequences, tests, coverage model, cocotb Makefile
fpga/       UART wrapper RTL, Arty XDC, Vivado build/program scripts
host/       run.py: UART host that checks the board against the model
scripts/    WSL setup, result + coverage checkers
```

## Next

- Waveform screenshots and a WaveDrom timing diagram
- Vivado utilization and timing numbers
- Board throughput and latency measurements
- SystemVerilog UVM port for Questa/Xcelium
