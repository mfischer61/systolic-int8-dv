"""Golden model for the INT8 systolic array.

y[m][j] = sum_k a[m][k] * w[k][j], computed in int64 and wrapped to
signed 32-bit, which matches the RTL's two's-complement accumulator.

Also holds the bit-packing helpers shared by the testbench and the
FPGA host script, so RTL, sim and board all use one convention:
    w_data[(k*N+j)*8 +: 8] = W[k][j]
    a_data[k*8 +: 8]       = a[k]
    y_data[j*32 +: 32]     = y[j]
"""

from __future__ import annotations

import numpy as np

N = 4
DW = 8
AW = 32


def wrap(x, bits: int = AW):
    """Wrap integers to signed `bits`-bit two's complement."""
    x = np.asarray(x, dtype=np.int64)
    mask = (1 << bits) - 1
    x = x & mask
    return np.where(x >= (1 << (bits - 1)), x - (1 << bits), x).astype(np.int64)


def gemm(a, w):
    """a: (M, N) int8-range ints, w: (N, N) int8-range ints -> (M, N) int32."""
    a = np.asarray(a, dtype=np.int64)
    w = np.asarray(w, dtype=np.int64)
    _check_int8(a)
    _check_int8(w)
    return wrap(a @ w)


def _check_int8(x):
    if x.size and (x.min() < -128 or x.max() > 127):
        raise ValueError("values must fit in signed INT8")


# ---------------------------------------------------------------- packing
def _to_u(v: int, bits: int) -> int:
    return int(v) & ((1 << bits) - 1)


def _to_s(v: int, bits: int) -> int:
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def pack_w(w, n: int = N) -> int:
    word = 0
    for k in range(n):
        for j in range(n):
            word |= _to_u(w[k][j], DW) << ((k * n + j) * DW)
    return word


def pack_a(row, n: int = N) -> int:
    word = 0
    for k in range(n):
        word |= _to_u(row[k], DW) << (k * DW)
    return word


def unpack_y(word: int, n: int = N) -> list[int]:
    return [_to_s(word >> (j * AW), AW) for j in range(n)]
