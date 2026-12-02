"""Checks the assistant's answers before an actuary sees them."""

# TASK 1.1: Write the answer check.
#
# The Assistant page runs every conversation in data/transcripts.json through this function.
# Right now it never finds anything, so every answer looks correct.
#
# A transcript looks like this:
#   id          number
#   question    what the user asked
#   tool_calls  list of {"tool", "args", "result"}; result is the raw JSON the tool returned
#   answer      the assistant's reply
#
# Return a list of problems in plain English, or an empty list if the answer is fine. Some basic
# grounding rules are:
#   1. Grounding: every number that states a data value must match a tool result at the precision
#      the answer shows. Numbers from the user's question count as sources too.
#   2. Formats: values can appear as money ($1,204.75), as a percentage of a tool fraction
#      (0.0342 -> 3.4%), or scaled ($2.15 million). Labels like "plan 3" or "step 12" aren't data.
#   3. Computation: a sum or difference the model worked out itself is a problem, even if it's right.
#   4. Direction: increased/raised/rose/up/higher and decreased/lowered/fell/down/lower must agree
#      with the sign of the source value.
#   5. Attribution: a value given for "plan N" must come from a tool call for that plan.
#      Tools write plan 6 as "P006".
#
# Keep the signature; the Assistant page and your tests depend on it. Don't edit transcripts.json.


import json
import re
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations

# A figure in prose: optional $, digits with optional thousands commas and decimals, then an optional
# percent sign or scale word. The lookbehind skips ids such as "P006" or "G2".
NUMBER = re.compile(
    r"(?<![\w.])\$?(?P<n>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<pct>\s?%)?"
    r"(?:\s?(?P<scale>(?i:million|billion|thousand)|mm|bn|[MBK])(?![A-Za-z]))?(?!\w)"
)
SCALES = {"thousand": 10**3, "k": 10**3, "million": 10**6, "mm": 10**6, "m": 10**6, "billion": 10**9, "bn": 10**9, "b": 10**9}

# "plan 3", "plans 6 and 7", "step 12", "factor 4": labels, not data values.
LABEL = re.compile(
    r"\b(?:plans?|steps?|factors?|runs?)\s+#?\d+(?:\s*(?:,|and|&|or|to|-|\u2013)\s*#?\d+)*", re.IGNORECASE
)
PLAN_LABEL = re.compile(r"\b(?:plan\s+#?|P0*)(\d+)\b(?!\s*(?:,|and|&|or)\s*\d)", re.IGNORECASE)
YEAR = re.compile(r"(?:\bin|\bfor|\bduring|\byear|\bPY|\bCY)\s*$", re.IGNORECASE)

UP = re.compile(
    r"\b(?:increas(?:e|ed|es|ing)|rais(?:e|ed|es|ing)|rose|rise[sn]?|rising|up|higher|grew|grow(?:s|n)?|gain(?:ed|s)?|climb(?:ed|s)?)\b",
    re.IGNORECASE,
)
DOWN = re.compile(
    r"\b(?:decreas(?:e|ed|es|ing)|lower(?:ed|s|ing)?|fell|fall(?:s|en)?|down|drop(?:ped|s)?|declin(?:e|ed|es)|reduc(?:e|ed|es|tion))\b",
    re.IGNORECASE,
)
CHANGE_KEY = re.compile(r"change|delta|diff|variance", re.IGNORECASE)
PLAN_ID = re.compile(r"^[A-Za-z]*0*(\d+)$")

# Row counts that look like a limit somebody put on the query rather than a real total.
CAP = re.compile(r"^[125]0{2,}$")
MAX_PAIRS = 300


class Source:
    """A number that a tool returned or the user typed."""

    def __init__(self, value: float, key: str, plan: int | None):
        self.value = value
        self.key = key
        self.plan = plan


def _plan_number(plan_id) -> int | None:
    match = PLAN_ID.match(plan_id) if isinstance(plan_id, str) else None
    return int(match.group(1)) if match else None


def _walk(node, key: str, plan: int | None, out: list[Source]) -> None:
    if isinstance(node, dict):
        plan = _plan_number(node["plan_id"]) if "plan_id" in node else plan
        for k, v in node.items():
            _walk(v, k, plan, out)
    elif isinstance(node, list):
        if key == "rows":
            out.append(Source(len(node), "row_count", plan))
        for v in node:
            _walk(v, key, plan, out)
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        out.append(Source(node, key, plan))
    elif isinstance(node, str) and " " in node:
        for value, _ in _figures(node):
            out.append(Source(value, key, plan))


def _figures(text: str):
    """(value, match) for each number in plain text, as a float, ignoring percent and scale."""
    for m in NUMBER.finditer(text):
        yield float(m.group("n").replace(",", "")), m


def _sources(transcript: dict) -> tuple[list[Source], list[Source]]:
    """(question numbers, tool numbers)."""
    question = [Source(v, "question", None) for v, _ in _figures(transcript.get("question", ""))]
    tools: list[Source] = []
    for call in transcript.get("tool_calls", []):
        result = call.get("result")
        plan = _plan_number((call.get("args") or {}).get("plan_id"))
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except ValueError:
                pass
        _walk(result, "result", plan, tools)
    return question, tools


def _places(shown: Decimal) -> int:
    return max(0, -shown.as_tuple().exponent)


def _matches(source: float, shown: Decimal, mode: str, scale: int) -> bool:
    """Does the source, formatted the way the answer formats it, give the number the answer shows?"""
    exact = Decimal(repr(abs(source)))
    if mode == "pct":
        exact *= 100
    elif scale > 1:
        exact /= scale
    return exact.quantize(Decimal(1).scaleb(-_places(shown)), rounding=ROUND_HALF_UP) == shown


def _computed_from(shown: Decimal, mode: str, scale: int, values: list[float]) -> str | None:
    """Describe a sum, difference or ratio of two source values that equals the shown number."""
    places = _places(shown)
    target = float(shown) * (scale if mode != "pct" else 0.01)
    tolerance = 0.5 * 10**-places * (scale if mode != "pct" else 0.01) + 1e-9
    for a, b in combinations(values[:MAX_PAIRS], 2):
        if abs(abs(a - b) - target) <= tolerance:
            return f"{a:g} and {b:g} differ by it"
        if abs(abs(a + b) - target) <= tolerance:
            return f"{a:g} + {b:g}"
        if mode == "pct" and b and abs(abs(a / b) - target) <= tolerance:
            return f"{a:g} / {b:g}"
        if mode == "pct" and a and abs(abs(b / a) - target) <= tolerance:
            return f"{b:g} / {a:g}"
    return None


def _sentences(text: str):
    start = 0
    for m in re.finditer(r"(?<=[.!?])\s+|\n+", text):
        yield start, text[start : m.start()]
        start = m.end()
    yield start, text[start:]


def _nearest(pattern: re.Pattern, text: str, position: int):
    best = None
    for m in pattern.finditer(text):
        distance = min(abs(m.start() - position), abs(m.end() - position))
        if best is None or distance < best[0]:
            best = (distance, m)
    return best


def _plan_for(sentence: str, position: int) -> int | None:
    labels = list(PLAN_LABEL.finditer(sentence))
    before = [m for m in labels if m.end() <= position]
    if before:
        return int(before[-1].group(1))
    return int(labels[0].group(1)) if len(labels) == 1 else None


def _looks_truncated(call: dict) -> bool:
    result = call.get("result")
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError:
            return False
    if not isinstance(result, dict):
        return False
    if result.get("truncated") or result.get("has_more") or result.get("next_cursor"):
        return True
    count = result.get("row_count")
    return isinstance(count, int) and bool(CAP.match(str(count)))


def check_answer(transcript: dict) -> list[str]:
    """Problems found in the answer. Empty means none."""
    answer = transcript.get("answer", "")
    question, tools = _sources(transcript)
    every = question + tools
    tool_values = list(dict.fromkeys(s.value for s in tools if s.key != "row_count"))
    problems: list[str] = []

    # Mask labels so "plan 3" and "step 12" are not read as data.
    masked = LABEL.sub(lambda m: " " * len(m.group()), answer)

    for offset, sentence in _sentences(masked):
        for m in NUMBER.finditer(sentence):
            text = m.group().strip()
            shown = Decimal(m.group("n").replace(",", ""))
            mode = "pct" if m.group("pct") else "plain"
            scale = SCALES.get((m.group("scale") or "").lower(), 1)
            hits = [s for s in every if _matches(s.value, shown, mode, scale)]

            # Rule 1 and 3: the number has to come from a tool result or the question.
            if not hits:
                if shown == shown.to_integral() and 1900 <= shown <= 2100 and YEAR.search(sentence[: m.start()]):
                    continue
                how = _computed_from(shown, mode, scale, tool_values)
                if how:
                    problems.append(
                        f"{text} is not in any tool result; the assistant computed it ({how}). "
                        "Arithmetic must come from a tool."
                    )
                else:
                    problems.append(f"{text} does not match any tool result or the question at the precision shown.")
                continue

            # Rule 5: a value given for plan N has to come from a call for plan N.
            plan = _plan_for(answer[offset : offset + len(sentence)], m.start())
            if plan is not None and not any(s.plan is None or s.plan == plan for s in hits):
                owners = sorted({s.plan for s in hits})
                problems.append(
                    f"{text} is given for plan {plan}, but it only appears in the tool result for "
                    + ", ".join(f"plan {o}" for o in owners)
                    + "."
                )

            # Rule 4: the direction word next to a change has to agree with its sign.
            changes = [s for s in hits if CHANGE_KEY.search(s.key) and s.value]
            if changes:
                up, down = _nearest(UP, sentence, m.start()), _nearest(DOWN, sentence, m.start())
                word = min((w for w in (up, down) if w), key=lambda w: w[0], default=None)
                if word:
                    says_up = word is up
                    if not any((s.value > 0) == says_up for s in changes):
                        problems.append(
                            f'"{word[1].group()}" is used with {text}, but the tool result says it '
                            f"{'fell' if says_up else 'rose'} ({changes[0].value:g})."
                        )

    # An answer that treats a capped result as the full picture is wrong even if it copies it faithfully.
    for call in transcript.get("tool_calls", []):
        if _looks_truncated(call):
            result = call["result"]
            result = json.loads(result) if isinstance(result, str) else result
            count = result.get("row_count")
            if count is not None and any(
                _matches(count, Decimal(m.group("n").replace(",", "")), "plain", 1) for m in NUMBER.finditer(masked)
            ):
                problems.append(
                    f"The {call.get('tool')} result has {count} rows, which looks like a row limit, so "
                    "the answer may be treating incomplete data as the full total."
                )

    return list(dict.fromkeys(problems))
