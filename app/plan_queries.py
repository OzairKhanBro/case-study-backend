"""Plan queries behind the Run comparison page and the assistant's tools."""

import duckdb

# The ALL channel is the plan total; RETAIL and MAIL are details of it, so summing every channel would
# double count. A plan can have several membership segments, so member months are summed per plan
# first; joining factors to membership row by row would repeat each factor once per segment.
COMPARE_SQL = """
WITH members AS (
    SELECT plan_id, SUM(member_months) AS member_months
    FROM membership
    GROUP BY plan_id
),
pmpm AS (
    SELECT f.run_id, f.plan_id, f.step, SUM(f.allowed) / m.member_months AS allowed_pmpm
    FROM factors f
    JOIN members m ON m.plan_id = f.plan_id
    WHERE f.channel = 'ALL' AND f.run_id IN (?, ?)
    GROUP BY f.run_id, f.plan_id, f.step, m.member_months
)
SELECT c.plan_id, c.step, c.allowed_pmpm AS current_pmpm, p.allowed_pmpm AS prior_pmpm,
       c.allowed_pmpm - p.allowed_pmpm AS change
FROM pmpm c
JOIN pmpm p ON p.plan_id = c.plan_id AND p.step = c.step AND p.run_id = ?
WHERE c.run_id = ?
ORDER BY c.plan_id, c.step
"""

PMPM_SQL = """
SELECT f.plan_id, f.step, SUM(f.allowed) / m.member_months AS allowed_pmpm
FROM factors f
JOIN (SELECT plan_id, SUM(member_months) AS member_months FROM membership GROUP BY plan_id) m
  ON m.plan_id = f.plan_id
WHERE f.run_id = ? AND f.channel = 'ALL'
GROUP BY f.plan_id, f.step, m.member_months
ORDER BY f.plan_id, f.step
"""


def connect(db_path: str) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(db_path, read_only=True)
    # The first parameterized query has a one-time setup cost (about 25 ms). Pay it here so it
    # doesn't show up in timings.
    con.execute("SELECT ?", [0])
    return con


def run_query(con: duckdb.DuckDBPyConnection, sql: str, params: list) -> list[dict]:
    # No LIMIT: a cap here silently dropped rows once a group had more than 10,000 plan-steps.
    cursor = con.execute(sql, params)
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def plan_step_pmpm(con: duckdb.DuckDBPyConnection, run_id: str) -> list[dict]:
    """Allowed PMPM for each plan and step in one run."""
    return run_query(con, PMPM_SQL, [run_id])


def compare_runs(con: duckdb.DuckDBPyConnection, current_run: str, prior_run: str) -> list[dict]:
    """Allowed PMPM for each plan and step in two runs, and the change between them."""
    return run_query(con, COMPARE_SQL, [current_run, prior_run, prior_run, current_run])
