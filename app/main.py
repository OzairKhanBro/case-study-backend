import json
from pathlib import Path

from fastapi import FastAPI, HTTPException

from app.assistant_check import check_answer
from app.plan_queries import compare_runs, connect

DATA = Path(__file__).resolve().parent.parent / "data"
GROUPS = ("small", "large")

app = FastAPI()


# Run comparison page
@app.get("/api/groups/{group}/compare")
def compare(group: str) -> list[dict]:
    if group not in GROUPS:
        raise HTTPException(status_code=404, detail=f"Unknown group: {group}")
    with connect(str(DATA / f"{group}.duckdb")) as con:
        return compare_runs(con, "current", "prior")


# Assistant page: recorded conversations, each with its answer check result
@app.get("/api/assistant/transcripts")
def transcripts() -> list[dict]:
    items = json.loads((DATA / "transcripts.json").read_text())
    return [{**item, "problems": check_answer(item)} for item in items]
