"""Plan queries behind the Run comparison page and the assistant's tools."""

# TASK 2.1: Make the numbers correct on the large group.
#
# data/control_totals_<group>.csv is the pricing model's own allowed PMPM for every run, plan, and step.
# Goal: for both groups, compare_runs returns one row per plan and step, and current_pmpm and
# prior_pmpm match the control totals to the cent. No query should silently drop rows.
#
# TASK 2.2: Make the large group fast.
#
# Goal: compare_runs on the large group runs in under a second on your laptop, with 2.1 still holding.
# Time it before and after each change.
#
# Keep the signatures of connect and compare_runs and the keys of each row; we run compare_runs
# when we review your work. Everything else in this file is fair game.

import duckdb

DEFAULT_LIMIT = 10_000

PMPM_SQL = """
SELECT f.plan_id, f.step, SUM(f.allowed) / MAX(m.member_months) AS allowed_pmpm
FROM factors f
JOIN membership m ON m.plan_id = f.plan_id
WHERE f.run_id = ?
GROUP BY f.plan_id, f.step
ORDER BY f.plan_id, f.step
"""


def connect(db_path: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(db_path, read_only=True)
    # The first parameterized query has a one-time setup cost (about 25 ms). Pay it here so it
    # doesn't show up in timings.
    con.execute("SELECT ?", [0])
    return con


def run_query(con: duckdb.DuckDBPyConnection, sql: str, params: list, limit: int = DEFAULT_LIMIT) -> list[dict]:
    cursor = con.execute(f"{sql} LIMIT {limit}", params)
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def plan_step_pmpm(con: duckdb.DuckDBPyConnection, run_id: str) -> list[dict]:
    """Allowed PMPM for each plan and step in one run."""
    return run_query(con, PMPM_SQL, [run_id])


def compare_runs(con: duckdb.DuckDBPyConnection, current_run: str, prior_run: str) -> list[dict]:
    """Allowed PMPM for each plan and step in two runs, and the change between them."""
    current = plan_step_pmpm(con, current_run)
    prior = plan_step_pmpm(con, prior_run)
    rows = []
    for row in current:
        match = next(r for r in prior if r["plan_id"] == row["plan_id"] and r["step"] == row["step"])
        rows.append(
            {
                "plan_id": row["plan_id"],
                "step": row["step"],
                "current_pmpm": row["allowed_pmpm"],
                "prior_pmpm": match["allowed_pmpm"],
                "change": row["allowed_pmpm"] - match["allowed_pmpm"],
            }
        )
    return rows
