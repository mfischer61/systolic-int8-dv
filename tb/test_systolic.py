"""pyuvm tests for the 4x4 systolic array.

Tests run in this order in one simulation, so functional coverage builds
up across them; the last test checks closure.

    make                      # whole regression
    make TESTCASE=RandomTest  # one test
    make RANDOM_SEED=123      # reproduce a seed
"""

from __future__ import annotations

import os

import cocotb
import pyuvm
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, with_timeout
from pyuvm import ConfigDB, uvm_root, uvm_test

import sa_coverage as cov
from sa_env import Env
from sa_seqs import DirectedSeq, RandomSeq

N_RANDOM = int(os.environ.get("N_RANDOM", "300"))


async def start_clock_and_reset(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst_n.value = 0
    dut.y_ready.value = 1
    dut.w_valid.value = 0
    dut.a_valid.value = 0
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1


class BaseTest(uvm_test):
    stall_prob = 0.0

    def build_phase(self):
        ConfigDB().set(None, "*", "DUT", cocotb.top)
        ConfigDB().set(None, "*", "STALL_PROB", self.stall_prob)
        self.env = Env("env", self)

    async def run_phase(self):
        self.raise_objection()
        await start_clock_and_reset(cocotb.top)
        await self.stimulus()
        await self.drain()
        self.drop_objection()

    async def stimulus(self):
        raise NotImplementedError

    async def drain(self):
        sb = self.env.scoreboard

        async def wait_empty():
            while sb.pending:
                await FallingEdge(cocotb.top.clk)
            await ClockCycles(cocotb.top.clk, 10)

        await with_timeout(wait_empty(), 200, "us")

    def check_phase(self):
        sb = self.env.scoreboard
        assert sb.errors == 0, f"{sb.errors} scoreboard errors"
        assert sb.pending == 0, f"{sb.pending} rows never came out"
        assert sb.checked > 0, "no rows checked"

    def report_phase(self):
        cov.report(self.logger)


@pyuvm.test()
class DirectedTest(BaseTest):
    """Corner cases, no backpressure."""

    async def stimulus(self):
        await DirectedSeq("directed").start(self.env.seqr)


@pyuvm.test()
class RandomTest(BaseTest):
    """Constrained-random jobs, no backpressure."""

    async def stimulus(self):
        await RandomSeq("random", n_jobs=N_RANDOM).start(self.env.seqr)


@pyuvm.test()
class BackpressureTest(BaseTest):
    """Random jobs with y_ready randomly low 40% of cycles."""

    stall_prob = 0.4

    async def stimulus(self):
        await RandomSeq("random_bp", n_jobs=N_RANDOM, gap_p=0.1).start(self.env.seqr)


@pyuvm.test()
class ResetTest(BaseTest):
    """Reset in the middle of traffic, then keep going."""

    stall_prob = 0.2

    async def stimulus(self):
        dut = cocotb.top
        for _ in range(3):
            seq = RandomSeq("pre_reset", n_jobs=5, max_rows=16, gap_p=0.0)
            task = cocotb.start_soon(seq.start(self.env.seqr))
            await ClockCycles(dut.clk, 23)
            await FallingEdge(dut.clk)
            dut.rst_n.value = 0
            await ClockCycles(dut.clk, 2)
            await FallingEdge(dut.clk)
            dut.rst_n.value = 1
            await task
            await self.drain()
        await RandomSeq("post_reset", n_jobs=20).start(self.env.seqr)


@pyuvm.test()
class CoverageClosure(BaseTest):
    """Runs last: short random top-up, then requires 100% functional coverage."""

    stall_prob = 0.3

    async def stimulus(self):
        await RandomSeq("topup", n_jobs=20).start(self.env.seqr)

    def check_phase(self):
        super().check_phase()
        cov.export(os.environ.get("COV_YAML", "functional_coverage.yml"))
        pct = cov.total_coverage()
        assert pct >= 100.0, f"functional coverage {pct:.1f}% < 100%"
