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


def check_answer(transcript: dict) -> list[str]:
    """Problems found in the answer. Empty means none."""
    return []
