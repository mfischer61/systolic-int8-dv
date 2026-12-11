"""pytest checks for the golden model (no simulator needed)."""

import numpy as np
import pytest

from model.gemm import gemm, pack_a, pack_w, unpack_y, wrap, N


def test_identity():
    a = np.arange(16).reshape(4, 4) - 8
    assert (gemm(a, np.eye(4, dtype=int)) == a).all()


def test_extremes():
    a = np.full((1, 4), -128)
    w = np.full((4, 4), -128)
    assert (gemm(a, w) == 4 * 16384).all()
    w = np.full((4, 4), 127)
    assert (gemm(a, w) == 4 * -128 * 127).all()


def test_wrap():
    assert wrap(2**31) == -(2**31)
    assert wrap(-(2**31) - 1) == 2**31 - 1


def test_matches_numpy_random():
    rng = np.random.default_rng(0)
    for _ in range(200):
        m = rng.integers(1, 9)
        a = rng.integers(-128, 128, size=(m, N))
        w = rng.integers(-128, 128, size=(N, N))
        assert (gemm(a, w) == a.astype(np.int64) @ w).all()


def test_rejects_out_of_range():
    with pytest.raises(ValueError):
        gemm([[128, 0, 0, 0]], np.zeros((4, 4)))


def test_pack_roundtrip():
    w = [[-128, -1, 0, 127]] * 4
    word = pack_w(w)
    assert (word & 0xFF) == 0x80
    assert ((word >> 24) & 0xFF) == 0x7F
    assert pack_a([1, -1, 0, -128]) == 0x80_00_FF_01
    y = [-(2**31), -1, 0, 2**31 - 1]
    packed = sum((v & 0xFFFFFFFF) << (32 * j) for j, v in enumerate(y))
    assert unpack_y(packed) == y
