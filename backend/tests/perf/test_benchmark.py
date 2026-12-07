"""Latency benchmark (CLAUDE.md section 5): evaluate one profile against all applicable schemes,
p95 < 300 ms server-side. Run explicitly:  pytest -m perf -s tests/perf

"All applicable schemes" = the profile's state + Pan India (the results page requires a state,
docs/PLAN.md D4). The no-state case (all 3,534 schemes) is measured and printed for information.
"""

import statistics
import time

import pytest

from app.eligibility.service import load_engine
from tests.scenario_profiles import SCENARIO_PROFILES

pytestmark = pytest.mark.perf

RUNS = 60
TARGET_P95_MS = 300.0


@pytest.fixture(scope="module")
def engine(db_engine):
    t0 = time.perf_counter()
    e = load_engine()
    print(f"\nstartup load (schemes+groups+conditions, gc.freeze): {time.perf_counter() - t0:.2f}s")
    return e


def _timings(engine, profile, runs=RUNS):
    engine.evaluate_all(profile)  # warm-up
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        engine.evaluate_all(profile)
        out.append((time.perf_counter() - t) * 1000)
    return out


def _p95(xs):
    return statistics.quantiles(xs, n=100)[94]


def _line(name, n, xs):
    return (f"{name:<28} schemes={n:>4}  p50={statistics.median(xs):6.1f} ms  p95={_p95(xs):6.1f} ms  "
            f"max={max(xs):6.1f} ms")


def test_evaluate_all_p95_under_300ms(engine):
    rb = engine.rb
    largest_state = max((s for s in rb.schemes_by_state if s != "Pan India"),
                        key=lambda s: len(rb.schemes_by_state[s]))
    cases = {name: SCENARIO_PROFILES[name].to_engine_dict()
             for name in ("tn_student", "household_farmer", "household_grandparent", "widow")}
    big = dict(SCENARIO_PROFILES["tn_student"].to_engine_dict(), state=largest_state, domicile=largest_state)
    cases[f"largest state ({largest_state})"] = big

    all_times, worst = [], 0.0
    print()
    for name, p in cases.items():
        xs = _timings(engine, p)
        all_times += xs
        worst = max(worst, _p95(xs))
        print(_line(name, len(engine.evaluate_all(p)), xs))
    print(_line("ALL state profiles", 0, all_times).replace("schemes=   0", "             "))

    no_state = SCENARIO_PROFILES["no_state_student"].to_engine_dict()
    xs = _timings(engine, no_state, runs=20)
    print(_line("no state (info only)", len(engine.evaluate_all(no_state)), xs))

    assert worst < TARGET_P95_MS, f"worst per-profile p95 {worst:.1f} ms >= {TARGET_P95_MS} ms"
