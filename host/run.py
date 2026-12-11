"""Send random matrices to the Arty over UART and check every result
against the same golden model the testbench uses.

    pip install pyserial numpy
    python host/run.py --port COM5            # Windows
    python host/run.py --port /dev/ttyUSB1    # Linux
    python host/run.py --port COM5 --jobs 100 --rows 16 --seed 1
"""

from __future__ import annotations

import argparse
import pathlib
import sys
import time

import numpy as np
import serial

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from model.gemm import N, gemm  # noqa: E402

SYNC, CMD_W, CMD_A, CMD_PING = 0xA5, 0x01, 0x02, 0x03


class Board:
    def __init__(self, port: str, baud: int):
        self.s = serial.Serial(port, baud, timeout=1.0)
        self.s.reset_input_buffer()

    def _read(self, n: int) -> bytes:
        data = self.s.read(n)
        if len(data) != n:
            raise TimeoutError(f"expected {n} bytes, got {len(data)}")
        return data

    def ping(self) -> bool:
        self.s.write(bytes([SYNC, CMD_PING]))
        return self._read(1) == b"\x5a"

    def load_w(self, w) -> None:
        payload = bytes(int(v) & 0xFF for v in np.asarray(w).reshape(-1))
        self.s.write(bytes([SYNC, CMD_W]) + payload)
        ack = self._read(1)
        if ack != b"\x01":
            raise RuntimeError(f"bad weight ack {ack!r}")

    def row(self, a) -> list[int]:
        payload = bytes(int(v) & 0xFF for v in a)
        self.s.write(bytes([SYNC, CMD_A]) + payload)
        raw = self._read(4 * N)
        return [int.from_bytes(raw[4 * j:4 * j + 4], "little", signed=True)
                for j in range(N)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--jobs", type=int, default=50)
    ap.add_argument("--rows", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    board = Board(args.port, args.baud)
    if not board.ping():
        print("no ping reply - check port, baud and bitstream")
        return 1

    errors = rows = 0
    t0 = time.perf_counter()
    for job in range(args.jobs):
        w = rng.integers(-128, 128, size=(N, N))
        a = rng.integers(-128, 128, size=(args.rows, N))
        board.load_w(w)
        exp = gemm(a, w)
        for m in range(args.rows):
            got = board.row(a[m])
            rows += 1
            if got != list(exp[m]):
                errors += 1
                print(f"job {job} row {m}: got {got} exp {list(exp[m])}")
    dt = time.perf_counter() - t0

    print(f"{rows} rows, {errors} errors, {rows / dt:.0f} rows/s (UART-bound)")
    print("PASS" if errors == 0 else "FAIL")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
