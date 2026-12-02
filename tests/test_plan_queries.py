from pathlib import Path

import pytest

from app.plan_queries import compare_runs, connect, plan_step_pmpm

SMALL = Path(__file__).resolve().parent.parent / "data" / "small.duckdb"


@pytest.fixture
def con():
    connection = connect(str(SMALL))
    yield connection
    connection.close()


def test_plan_step_pmpm_returns_each_plan_and_step(con):
    rows = plan_step_pmpm(con, "current")
    assert len(rows) == 5 * 30
    assert len({(r["plan_id"], r["step"]) for r in rows}) == 5 * 30


def test_plan_step_pmpm_value(con):
    rows = {(r["plan_id"], r["step"]): r for r in plan_step_pmpm(con, "current")}
    assert rows[("P0001", 1)]["allowed_pmpm"] == pytest.approx(108.30, abs=0.01)


def test_compare_runs_change(con):
    rows = {(r["plan_id"], r["step"]): r for r in compare_runs(con, "current", "prior")}
    assert rows[("P0003", 30)]["current_pmpm"] == pytest.approx(106.69, abs=0.01)
    assert rows[("P0003", 30)]["prior_pmpm"] == pytest.approx(108.08, abs=0.01)
    assert rows[("P0003", 30)]["change"] == pytest.approx(-1.39, abs=0.01)


# TASK 2.3: Test the numbers.
#
# The tests above only use the small group, so they pass even though the large group is wrong.
# Add tests that check compare_runs against data/control_totals_<group>.csv for both groups:
# row count, the set of plans and steps, and every value to the cent. They should fail on the
# original code and pass once 2.1 is done.


import csv
import time

GROUPS = ("small", "large")
DATA = SMALL.parent


def load_controls(group):
    with open(DATA / f"control_totals_{group}.csv") as f:
        return {(r["run_id"], r["plan_id"], int(r["step"])): float(r["allowed_pmpm"]) for r in csv.DictReader(f)}


@pytest.fixture(params=GROUPS)
def group_rows(request):
    group = request.param
    connection = connect(str(DATA / f"{group}.duckdb"))
    try:
        rows = compare_runs(connection, "current", "prior")
    finally:
        connection.close()
    return group, rows


def test_compare_runs_one_row_per_plan_and_step(group_rows):
    group, rows = group_rows
    controls = load_controls(group)
    expected = {(plan, step) for (run, plan, step) in controls if run == "current"}
    keys = [(r["plan_id"], r["step"]) for r in rows]
    assert len(keys) == len(set(keys)) == len(expected)
    assert set(keys) == expected


def test_compare_runs_matches_control_totals_to_the_cent(group_rows):
    group, rows = group_rows
    controls = load_controls(group)
    for r in rows:
        key = (r["plan_id"], r["step"])
        assert r["current_pmpm"] == pytest.approx(controls[("current",) + key], abs=0.005), key
        assert r["prior_pmpm"] == pytest.approx(controls[("prior",) + key], abs=0.005), key
        assert r["change"] == pytest.approx(r["current_pmpm"] - r["prior_pmpm"])


def test_plan_step_pmpm_large_group_is_not_truncated():
    con = connect(str(DATA / "large.duckdb"))
    try:
        assert len(plan_step_pmpm(con, "current")) == 800 * 30
    finally:
        con.close()


def test_compare_runs_large_group_is_fast():
    con = connect(str(DATA / "large.duckdb"))
    try:
        start = time.perf_counter()
        compare_runs(con, "current", "prior")
        assert time.perf_counter() - start < 1.0
    finally:
        con.close()
