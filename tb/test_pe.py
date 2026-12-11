"""Quick directed tests for a single processing element (block B6)."""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly


def s(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.en.value = 0
    dut.w_load.value = 0
    dut.w_in.value = 0
    dut.a_in.value = 0
    dut.psum_in.value = 0
    for _ in range(2):
        await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)


async def mac(dut, w, a, psum):
    dut.w_load.value = 1
    dut.w_in.value = w & 0xFF
    await FallingEdge(dut.clk)
    dut.w_load.value = 0
    dut.en.value = 1
    dut.a_in.value = a & 0xFF
    dut.psum_in.value = psum & 0xFFFFFFFF
    await FallingEdge(dut.clk)
    dut.en.value = 0
    await ReadOnly()
    got = s(int(dut.psum_out.value), 32)
    a_out = s(int(dut.a_out.value), 8)
    await FallingEdge(dut.clk)
    return got, a_out


@cocotb.test()
async def test_signed_corners(dut):
    await setup(dut)
    cases = [(-128, -128, 0), (-128, 127, 0), (127, 127, 0), (0, -128, 5),
             (-1, -1, -1), (1, -128, 2**31 - 1)]
    for w, a, p in cases:
        got, a_out = await mac(dut, w, a, p)
        exp = s(p + a * w, 32)
        assert got == exp, f"w={w} a={a} p={p}: got {got} exp {exp}"
        assert a_out == a


@cocotb.test()
async def test_hold_when_disabled(dut):
    await setup(dut)
    got, _ = await mac(dut, 3, 7, 10)
    dut.a_in.value = 99
    dut.psum_in.value = 1234
    for _ in range(3):
        await FallingEdge(dut.clk)
    await ReadOnly()
    assert s(int(dut.psum_out.value), 32) == got


@cocotb.test()
async def test_random(dut):
    await setup(dut)
    for _ in range(500):
        w, a = random.randint(-128, 127), random.randint(-128, 127)
        p = random.randint(-(2**31), 2**31 - 1)
        got, _ = await mac(dut, w, a, p)
        assert got == s(p + a * w, 32)
