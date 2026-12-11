"""Sequences: directed corner cases and constrained-random traffic."""

from __future__ import annotations

import random

import numpy as np
from pyuvm import uvm_sequence

from model.gemm import N
from sa_env import Job

CORNERS = [-128, -1, 0, 1, 127]


def rng():
    # seeded from Python's random, which cocotb seeds from RANDOM_SEED
    return np.random.default_rng(random.getrandbits(32))


def biased_int8(r, shape, corner_p=0.25):
    """Uniform INT8, but with corner_p of values forced to a corner."""
    x = r.integers(-128, 128, size=shape)
    mask = r.random(shape) < corner_p
    x[mask] = r.choice(CORNERS, size=int(mask.sum()))
    return x


class _Base(uvm_sequence):
    async def send(self, job):
        await self.start_item(job)
        await self.finish_item(job)


class DirectedSeq(_Base):
    """Block B11-B13 corner cases, no randomness."""

    async def body(self):
        eye = np.eye(N, dtype=np.int64)
        ramp = np.arange(N * N).reshape(N, N) - 8
        full = lambda v, m=1: np.full((m, N), v)

        # identity, zero, extremes
        await self.send(Job("identity", eye, ramp[:N]))
        await self.send(Job("zeros", np.zeros((N, N)), ramp[:N]))
        await self.send(Job("min_x_min", np.full((N, N), -128), full(-128, 2)))
        await self.send(Job("min_x_max", np.full((N, N), 127), full(-128, 2)))
        await self.send(Job("max_x_max", np.full((N, N), 127), full(127, 2)))
        await self.send(Job("pm_one", np.full((N, N), -1), full(1, 2)))

        # single non-zero weight walked over all 16 positions
        for k in range(N):
            for j in range(N):
                w = np.zeros((N, N), dtype=np.int64)
                w[k][j] = -128 if (k + j) % 2 else 127
                await self.send(Job(f"one_w_{k}{j}", w, ramp[:N]))

        # single non-zero activation in each lane
        w = ramp.copy()
        for k in range(N):
            a = np.zeros((1, N), dtype=np.int64)
            a[0][k] = -128
            await self.send(Job(f"one_a_{k}", w, a))

        # long back-to-back burst, then reuse weights without reload
        a = np.tile(ramp, (5, 1))[:20]
        await self.send(Job("burst20", ramp, a))
        await self.send(Job("no_reload", ramp, -a[:4], load_w=False))


class RandomSeq(_Base):
    """Constrained-random jobs: biased values, random M and gaps."""

    def __init__(self, name="random", n_jobs=200, max_rows=24, gap_p=0.3):
        super().__init__(name)
        self.n_jobs = n_jobs
        self.max_rows = max_rows
        self.gap_p = gap_p

    async def body(self):
        r = rng()
        for i in range(self.n_jobs):
            m = int(r.integers(1, self.max_rows + 1))
            w = biased_int8(r, (N, N))
            a = biased_int8(r, (m, N))
            gaps = [int(r.integers(1, 4)) if r.random() < self.gap_p else 0
                    for _ in range(m)]
            load_w = i == 0 or r.random() < 0.9
            await self.send(Job(f"rand{i}", w, a, gaps, load_w))
