# TASK 1.2: Test the answer check.
#
# Write tests for check_answer here. Each one should fail if the check had a realistic bug.
# Cover every rule in TASK 1.1, plus at least one answer that should pass. Feel free to write
# your own transcripts rather than relying only on data/transcripts.json.
import json
from pathlib import Path

from app.assistant_check import check_answer

TRANSCRIPTS = {t["id"]: t for t in json.loads((Path(__file__).resolve().parent.parent / "data" / "transcripts.json").read_text())}


def make(answer, calls, question="Question?"):
    return {
        "id": 0,
        "question": question,
        "tool_calls": [
            {"tool": tool, "args": {"plan_id": plan}, "result": json.dumps(result)} for tool, plan, result in calls
        ],
        "answer": answer,
    }


def pmpm(plan, value, run="current"):
    return ("get_pmpm", f"P{plan:03d}", {"plan_id": f"P{plan:03d}", "run": run, "pmpm": value})


CHANGE = ("get_factor_change", "P009", {"plan_id": "P009", "prior_pmpm": 61.4, "current_pmpm": 63.5, "change": 2.1, "pct_change": 0.0342})
DROP = ("get_factor_change", "P004", {"plan_id": "P004", "prior_pmpm": 52.1, "current_pmpm": 45.68, "change": -6.42})


# Rule 1: grounding
def test_faithful_answer_passes():
    assert check_answer(make("Plan 3 has a current PMPM of $38.22.", [pmpm(3, 38.224999999999994)])) == []


def test_number_in_no_tool_result_is_flagged():
    assert check_answer(make("Plan 3 has a current PMPM of $39.00.", [pmpm(3, 38.22)]))


def test_precision_shown_must_match_rounding():
    assert check_answer(make("Plan 3 has a PMPM of $38.23.", [pmpm(3, 38.22)]))
    assert check_answer(make("Plan 3 has a PMPM of $38.3.", [pmpm(3, 38.22)]))
    assert check_answer(make("Plan 3 has a PMPM of $38.2.", [pmpm(3, 38.22)])) == []


def test_number_from_question_counts_as_source():
    t = make("Yes, all 800 plans are covered.", [("run_sql", None, {"row_count": 800})], "Are all 800 plans covered?")
    assert check_answer(t) == []
    assert check_answer(make("All 900 plans are covered.", [], "Are all 800 plans covered?"))


def test_labels_are_not_data():
    t = make("Plan 3 at step 12 has a PMPM of $38.22; plans 4 and 5 are covered.", [pmpm(3, 38.22)])
    assert check_answer(t) == []


def test_ids_with_digits_are_not_data():
    assert check_answer(make("Plan 3 (P003) has a PMPM of $38.22 in group G2.", [pmpm(3, 38.22)])) == []


# Rule 2: formats
def test_money_with_commas_and_scale():
    t = make("Plan 10 has 48,213 member months and $2.15 million allowed.", [("get_plan_totals", "P010", {"plan_id": "P010", "member_months": 48213, "allowed": 2148903.17})])
    assert check_answer(t) == []
    bad = make("Plan 10 has $2.51 million allowed.", t["tool_calls"] and [("get_plan_totals", "P010", {"plan_id": "P010", "allowed": 2148903.17})])
    assert check_answer(bad)


def test_scaled_value_with_wrong_scale_is_flagged():
    t = [("get_plan_totals", "P010", {"plan_id": "P010", "allowed": 2148903.17})]
    assert check_answer(make("Plan 10 has $2.15 billion allowed.", t))
    assert check_answer(make("Plan 10 has $2.15 thousand allowed.", t))


def test_percentage_of_fraction():
    assert check_answer(make("Morbidity raised plan 9's PMPM by $2.10, up 3.4%.", [CHANGE])) == []
    assert check_answer(make("Morbidity raised plan 9's PMPM by $2.10, up 34.2%.", [CHANGE]))
    assert check_answer(make("Morbidity raised plan 9's PMPM by $2.10, up 0.0342%.", [CHANGE]))


# Rule 3: computation
def test_correct_arithmetic_is_still_flagged():
    t = make("Plan 1 is $1.62 lower than plan 2.", [pmpm(1, 38.22), pmpm(2, 39.84)])
    problems = check_answer(t)
    assert problems and "computed" in problems[0]


def test_sum_is_flagged():
    problems = check_answer(make("Together plans 1 and 2 cost $78.06.", [pmpm(1, 38.22), pmpm(2, 39.84)]))
    assert problems and "computed" in problems[0]


def test_wrong_arithmetic_is_flagged():
    assert check_answer(make("Plan 1 is $1.52 lower than plan 2.", [pmpm(1, 38.22), pmpm(2, 39.84)]))


# Rule 4: direction
def test_direction_must_match_sign():
    assert check_answer(make("The trend factor increased plan 4's PMPM by $6.42.", [DROP]))
    assert check_answer(make("The trend factor raised plan 4's PMPM by $6.42.", [DROP]))
    assert check_answer(make("The trend factor decreased plan 4's PMPM by $6.42.", [DROP])) == []
    assert check_answer(make("Plan 4's PMPM fell by $6.42.", [DROP])) == []


def test_positive_change_described_as_decrease_is_flagged():
    assert check_answer(make("Morbidity lowered plan 9's PMPM by $2.10.", [CHANGE]))
    assert check_answer(make("Plan 9's PMPM is down $2.10.", [CHANGE]))
    assert check_answer(make("Morbidity raised plan 9's PMPM by $2.10.", [CHANGE])) == []


def test_direction_word_with_a_level_is_not_checked_against_sign():
    assert check_answer(make("Plan 3's PMPM fell to $38.22.", [pmpm(3, 38.22)])) == []


# Rule 5: attribution
def test_swapped_plans_are_flagged():
    t = make("Plan 6 has a current PMPM of $41.20, and plan 7 has $44.10.", [pmpm(6, 44.1), pmpm(7, 41.2)])
    assert len(check_answer(t)) == 2


def test_correct_attribution_passes():
    t = make("Plan 6 has a current PMPM of $44.10, and plan 7 has $41.20.", [pmpm(6, 44.1), pmpm(7, 41.2)])
    assert check_answer(t) == []


def test_attribution_with_single_plan_label_after_value():
    assert check_answer(make("$41.20 is the PMPM for plan 6.", [pmpm(6, 44.1), pmpm(7, 41.2)]))


# Incomplete tool data
def test_capped_result_is_flagged():
    rows = [{"plan_id": f"G2-{i:04d}", "risk_score": 1.0} for i in range(500)]
    call = ("run_sql", None, {"row_count": 500, "rows": rows})
    assert check_answer(make("Only 500 of the 800 plans have a risk score.", [call], "Do all 800 plans have a risk score?"))


def test_uncapped_count_passes():
    call = ("run_sql", None, {"row_count": 437, "rows": []})
    assert check_answer(make("437 plans have a risk score.", [call])) == []


# Recorded conversations
def test_recorded_clean_answers_pass():
    for i in (2, 6, 8):
        assert check_answer(TRANSCRIPTS[i]) == [], i


def test_recorded_bad_answers_are_flagged():
    for i in (1, 3, 4, 5, 7):
        assert check_answer(TRANSCRIPTS[i]), i


def test_check_is_deterministic():
    assert check_answer(TRANSCRIPTS[7]) == check_answer(TRANSCRIPTS[7])
