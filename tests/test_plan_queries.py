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
