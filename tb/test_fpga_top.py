"""End-to-end sim of the board wrapper: bit-banged UART frames in,
result bytes out, checked against the golden model (block B28).

Built with CLK_HZ=16, BAUD=1 so one UART bit = 16 clocks (fast sim).
"""

import random

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from model.gemm import N, gemm

CPB = 16


async def uart_send(dut, byte):
    bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
    for b in bits:
        dut.uart_txd_in.value = b
        await ClockCycles(dut.CLK100MHZ, CPB)


async def uart_recv(dut, timeout_bits=400):
    for _ in range(timeout_bits * CPB):
        await FallingEdge(dut.CLK100MHZ)
        if int(dut.uart_rxd_out.value) == 0:
            break
    else:
        raise TimeoutError("no start bit")
    await ClockCycles(dut.CLK100MHZ, CPB // 2)   # middle of start bit
    val = 0
    for i in range(8):
        await ClockCycles(dut.CLK100MHZ, CPB)
        val |= int(dut.uart_rxd_out.value) << i
    await ClockCycles(dut.CLK100MHZ, CPB)        # stop bit
    assert int(dut.uart_rxd_out.value) == 1, "bad stop bit"
    return val


async def send(dut, data):
    for b in data:
        await uart_send(dut, b & 0xFF)


async def setup(dut):
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    dut.uart_txd_in.value = 1
    dut.ck_rst.value = 0
    await ClockCycles(dut.CLK100MHZ, 10)
    dut.ck_rst.value = 1
    await ClockCycles(dut.CLK100MHZ, 10)


@cocotb.test()
async def test_ping(dut):
    await setup(dut)
    await send(dut, [0xA5, 0x03])
    assert await uart_recv(dut) == 0x5A


@cocotb.test()
async def test_matmul_over_uart(dut):
    await setup(dut)
    r = np.random.default_rng(random.getrandbits(32))
    for _ in range(3):
        w = r.integers(-128, 128, size=(N, N))
        w[0][0], w[3][3] = -128, 127
        await send(dut, [0xA5, 0x01] + [int(v) for v in w.reshape(-1)])
        assert await uart_recv(dut) == 0x01
        a = r.integers(-128, 128, size=(3, N))
        a[0] = -128
        exp = gemm(a, w)
        for m in range(len(a)):
            await send(dut, [0xA5, 0x02] + [int(v) for v in a[m]])
            raw = bytes([await uart_recv(dut) for _ in range(4 * N)])
            got = [int.from_bytes(raw[4 * j:4 * j + 4], "little", signed=True)
                   for j in range(N)]
            assert got == list(exp[m]), f"got {got} exp {list(exp[m])}"
    assert int(dut.led.value) & 0b1000 == 0, "error LED set"


@cocotb.test()
async def test_bad_sync_sets_error(dut):
    await setup(dut)
    await send(dut, [0x00])
    await ClockCycles(dut.CLK100MHZ, 4)
    assert int(dut.led.value) & 0b1000, "error LED not set"
