"""Functional coverage model (cocotb-coverage).

Goal: every bin below hit at least once across the regression.
"""

from cocotb_coverage.coverage import CoverCross, CoverPoint, coverage_db

VALUE_BINS = ["min", "neg", "m1", "zero", "p1", "pos", "max"]
SIGN_BINS = ["neg", "zero", "pos"]
STALL_BINS = ["0", "1", "2-4", "5+"]
EVENT_BINS = [
    "back_to_back",          # rows accepted on consecutive cycles
    "gap",                   # idle cycle(s) between rows
    "reload_after_traffic",  # new weights after rows were sent
    "reload_waited",         # w_valid held while pipeline drained
    "reset_in_flight",       # reset with rows still in the pipeline
    "long_burst",            # 16+ rows back to back
]


def value_cat(v: int) -> str:
    if v == -128:
        return "min"
    if v == 127:
        return "max"
    if v == -1:
        return "m1"
    if v == 0:
        return "zero"
    if v == 1:
        return "p1"
    return "neg" if v < 0 else "pos"


def sign_cat(v: int) -> str:
    return "zero" if v == 0 else ("neg" if v < 0 else "pos")


def stall_cat(n: int) -> str:
    if n <= 1:
        return str(n)
    return "2-4" if n <= 4 else "5+"


@CoverPoint("sa.a_value", xf=lambda a, w: value_cat(a), bins=VALUE_BINS)
@CoverPoint("sa.w_value", xf=lambda a, w: value_cat(w), bins=VALUE_BINS)
@CoverPoint("sa.a_sign", xf=lambda a, w: sign_cat(a), bins=SIGN_BINS)
@CoverPoint("sa.w_sign", xf=lambda a, w: sign_cat(w), bins=SIGN_BINS)
@CoverCross("sa.sign_cross", items=["sa.a_sign", "sa.w_sign"])
def sample_mac(a: int, w: int) -> None:
    pass


@CoverPoint("sa.out_stall", xf=lambda n: stall_cat(n), bins=STALL_BINS)
def sample_stall(n: int) -> None:
    pass


@CoverPoint("sa.event", xf=lambda e: e, bins=EVENT_BINS)
def sample_event(e: str) -> None:
    pass


def total_coverage() -> float:
    return coverage_db["sa"].cover_percentage


def report(log) -> None:
    log.info("Functional coverage:")
    for name in ["sa.a_value", "sa.w_value", "sa.sign_cross",
                 "sa.out_stall", "sa.event"]:
        item = coverage_db[name]
        log.info("  %-16s %6.1f%%  (%d/%d bins)", name, item.cover_percentage,
                 item.coverage, item.size)
    log.info("  %-16s %6.1f%%", "TOTAL", total_coverage())


def export(path: str) -> None:
    coverage_db.export_to_yaml(filename=path)
