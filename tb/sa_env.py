"""pyuvm testbench components for the systolic array.

    test
     └── env
          ├── agent: sequencer -> driver (weights + rows)
          ├── ready_driver (random backpressure on y_ready)
          ├── in_monitor  ──┬─> scoreboard.in_port   (expected = golden model)
          │                 └─> coverage.in_port
          ├── out_monitor ──┬─> scoreboard.out_port  (compare)
          │                 └─> coverage.out_port
          ├── scoreboard
          └── coverage

All monitors sample at the falling edge (ReadOnly), when every signal,
including the combinational ready, has settled. A handshake seen there
happens on the next rising edge.
"""

from __future__ import annotations

import random
from collections import deque

import numpy as np
from cocotb.triggers import FallingEdge, ReadOnly
from pyuvm import (ConfigDB, uvm_analysis_port, uvm_component, uvm_driver,
                   uvm_env, uvm_sequence_item, uvm_sequencer, uvm_subscriber)

import sa_coverage as cov
from model.gemm import N, gemm, pack_a, pack_w, unpack_y


# ------------------------------------------------------------- transaction
class Job(uvm_sequence_item):
    """One weight load followed by M activation rows.

    gaps[i] = idle cycles inserted before row i.
    """

    def __init__(self, name="job", w=None, a=None, gaps=None, load_w=True):
        super().__init__(name)
        self.w = np.zeros((N, N), dtype=np.int64) if w is None else np.asarray(w)
        self.a = np.zeros((1, N), dtype=np.int64) if a is None else np.asarray(a)
        self.gaps = [0] * len(self.a) if gaps is None else list(gaps)
        self.load_w = load_w

    def __str__(self):
        return f"Job(M={len(self.a)}, load_w={self.load_w})"


# --------------------------------------------------------------- drivers
class Driver(uvm_driver):
    def build_phase(self):
        self.dut = ConfigDB().get(self, "", "DUT")

    async def run_phase(self):
        d = self.dut
        d.w_valid.value = 0
        d.a_valid.value = 0
        d.w_data.value = 0
        d.a_data.value = 0
        await FallingEdge(d.clk)
        while True:
            job = await self.seq_item_port.get_next_item()
            if job.load_w:
                await self._handshake(d.w_valid, d.w_ready, d.w_data, pack_w(job.w))
            for row, gap in zip(job.a, job.gaps):
                for _ in range(gap):
                    await FallingEdge(d.clk)
                await self._handshake(d.a_valid, d.a_ready, d.a_data, pack_a(row))
            self.seq_item_port.item_done()

    async def _handshake(self, valid, ready, data, word):
        """Called at a falling edge; returns at the falling edge after the transfer."""
        valid.value = 1
        data.value = word
        while True:
            await ReadOnly()
            fired = bool(ready.value)
            await FallingEdge(self.dut.clk)
            if fired:
                break
        valid.value = 0


class ReadyDriver(uvm_component):
    """Drives y_ready. stall_prob = chance of holding ready low each cycle."""

    def build_phase(self):
        self.dut = ConfigDB().get(self, "", "DUT")
        try:
            self.stall_prob = ConfigDB().get(self, "", "STALL_PROB")
        except Exception:
            self.stall_prob = 0.0

    async def run_phase(self):
        d = self.dut
        while True:
            await FallingEdge(d.clk)
            stall = random.random() < self.stall_prob
            # occasional long stall to reach the 5+ bin
            if stall and random.random() < 0.1:
                d.y_ready.value = 0
                for _ in range(random.randint(5, 8)):
                    await FallingEdge(d.clk)
            d.y_ready.value = 0 if stall else 1


# --------------------------------------------------------------- monitors
class InMonitor(uvm_component):
    """Publishes ('RST',), ('W', matrix), ('A', row), ('WWAIT',)."""

    def build_phase(self):
        self.dut = ConfigDB().get(self, "", "DUT")
        self.ap = uvm_analysis_port("ap", self)

    async def run_phase(self):
        d = self.dut
        while True:
            await FallingEdge(d.clk)
            await ReadOnly()
            if not int(d.rst_n.value):
                self.ap.write(("RST",))
                continue
            if int(d.w_valid.value):
                if int(d.w_ready.value):
                    self.ap.write(("W", _unpack_w(int(d.w_data.value))))
                else:
                    self.ap.write(("WWAIT",))
            if int(d.a_valid.value) and int(d.a_ready.value):
                self.ap.write(("A", _unpack_a(int(d.a_data.value))))
            else:
                self.ap.write(("IDLE",))


class OutMonitor(uvm_component):
    """Publishes (row, stall_cycles) for each output handshake."""

    def build_phase(self):
        self.dut = ConfigDB().get(self, "", "DUT")
        self.ap = uvm_analysis_port("ap", self)

    async def run_phase(self):
        d = self.dut
        stall = 0
        while True:
            await FallingEdge(d.clk)
            await ReadOnly()
            if not int(d.rst_n.value):
                stall = 0
                continue
            if int(d.y_valid.value):
                if int(d.y_ready.value):
                    self.ap.write((unpack_y(int(d.y_data.value)), stall))
                    stall = 0
                else:
                    stall += 1


def _s8(v):
    return v - 256 if v & 0x80 else v


def _unpack_w(word):
    return np.array([[_s8((word >> ((k * N + j) * 8)) & 0xFF) for j in range(N)]
                     for k in range(N)], dtype=np.int64)


def _unpack_a(word):
    return np.array([_s8((word >> (k * 8)) & 0xFF) for k in range(N)], dtype=np.int64)


# --------------------------------------------------- scoreboard + coverage
class _Port(uvm_subscriber):
    def __init__(self, name, parent, cb):
        super().__init__(name, parent)
        self.cb = cb

    def write(self, t):
        self.cb(t)


class Scoreboard(uvm_component):
    def build_phase(self):
        self.in_port = _Port("in_port", self, self.on_in)
        self.out_port = _Port("out_port", self, self.on_out)
        self.w = np.zeros((N, N), dtype=np.int64)
        self.expected = deque()
        self.checked = 0
        self.errors = 0

    def on_in(self, t):
        kind = t[0]
        if kind == "RST":
            self.w[:] = 0
            self.expected.clear()
        elif kind == "W":
            self.w = t[1].copy()
        elif kind == "A":
            self.expected.append((t[1].copy(), list(gemm(t[1][None, :], self.w)[0])))

    def on_out(self, t):
        got, _ = t
        if not self.expected:
            self.errors += 1
            self.logger.error(f"unexpected output row {got}")
            return
        a, exp = self.expected.popleft()
        self.checked += 1
        if got != exp:
            self.errors += 1
            if self.errors <= 10:
                self.logger.error(f"MISMATCH a={a.tolist()} W=\n{self.w}\n"
                                  f"  got {got}\n  exp {exp}")

    @property
    def pending(self):
        return len(self.expected)

    def report_phase(self):
        self.logger.info(f"scoreboard: {self.checked} rows checked, "
                         f"{self.errors} errors, {self.pending} pending")


class Coverage(uvm_component):
    def build_phase(self):
        self.in_port = _Port("in_port", self, self.on_in)
        self.out_port = _Port("out_port", self, self.on_out)
        self.w = np.zeros((N, N), dtype=np.int64)
        self.prev = None
        self.run_len = 0
        self.rows_seen = 0
        self.in_flight = 0

    def on_in(self, t):
        kind = t[0]
        if kind == "RST":
            if self.in_flight > 0:
                cov.sample_event("reset_in_flight")
            self.w[:] = 0
            self.in_flight = 0
            self.prev = None
            self.run_len = 0
            return
        if kind == "WWAIT":
            cov.sample_event("reload_waited")
            return
        if kind == "W":
            if self.rows_seen:
                cov.sample_event("reload_after_traffic")
            self.w = t[1].copy()
            return
        if kind == "A":
            row = t[1]
            for k in range(N):
                for j in range(N):
                    cov.sample_mac(int(row[k]), int(self.w[k][j]))
            if self.prev == "A":
                self.run_len += 1
                cov.sample_event("back_to_back")
                if self.run_len >= 16:
                    cov.sample_event("long_burst")
            else:
                self.run_len = 1
                if self.prev == "IDLE" and self.rows_seen:
                    cov.sample_event("gap")
            self.rows_seen += 1
            self.in_flight += 1
        self.prev = kind

    def on_out(self, t):
        _, stall = t
        self.in_flight = max(0, self.in_flight - 1)
        cov.sample_stall(stall)


# -------------------------------------------------------------- agent/env
class Env(uvm_env):
    def build_phase(self):
        self.seqr = uvm_sequencer("seqr", self)
        self.driver = Driver("driver", self)
        self.ready_driver = ReadyDriver("ready_driver", self)
        self.in_mon = InMonitor("in_mon", self)
        self.out_mon = OutMonitor("out_mon", self)
        self.scoreboard = Scoreboard("scoreboard", self)
        self.coverage = Coverage("coverage", self)

    def connect_phase(self):
        self.driver.seq_item_port.connect(self.seqr.seq_item_export)
        self.in_mon.ap.connect(self.scoreboard.in_port.analysis_export)
        self.in_mon.ap.connect(self.coverage.in_port.analysis_export)
        self.out_mon.ap.connect(self.scoreboard.out_port.analysis_export)
        self.out_mon.ap.connect(self.coverage.out_port.analysis_export)
