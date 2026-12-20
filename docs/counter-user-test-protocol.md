# Pharmacist user test of counter mode (L2.1)

**Not run yet. No result exists.** This is the protocol and the log template. Every number later reported comes from
`docs/templates/counter_user_test_log.csv` filled in during real sessions, with n next to it (`rule.md` §1, §7).

## Goal
With 5 to 10 real checks, compare the counter tool with the pharmacist's usual manual lookup on **time** and on **what each one found or missed**.

## Who and how many
1 to 3 pharmacists who agree to take part. 5 to 10 checks in total. Write the real count; do not round it up.

## What counts as a check
A medicine list the pharmacist actually handles at the counter (or would). **Record no customer name, age, phone or prescription image.** The log keeps the medicines as generic names and a check id only. The filled log stays outside git; the team reports aggregates.

## Procedure (per check)
1. Pharmacist (not the team) chooses the list. Record `n_meds`.
2. Alternate which method goes first across checks (tool first, manual first) so order does not decide the result. Record the order.
3. **Manual lookup:** the pharmacist uses whatever they normally use. Record what it was (`manual_method`: free text). Do not assume.
4. **Tool:** enter the list in `/quick-check`, read the result. Do not coach.
5. Time with a stopwatch from "list in hand" to "answer stated aloud". Record seconds for both.
6. Pharmacist states what each method found: interactions, repeats, anything they could not check.
7. Pharmacist judges any difference: who was right, and why. Their judgement is the ground truth for that check. Record it as they say it.

## What to record (columns of the log)
`check_id, date, pharmacist_ref, n_meds, order, manual_method, manual_seconds, tool_seconds, manual_found, tool_found, only_tool_found, only_manual_found, tool_false_alarm, names_not_linked, ui_problem, pharmacist_comment, would_use_slip (yes/no/unsure)`.
`pharmacist_ref` is a code (P1, P2), not a name.

## Errors to look for ("what mistakes were found")
- **only_tool_found:** the tool showed something the manual method missed;
- **only_manual_found:** the manual method found something the tool did not (a coverage gap: "no record" is not "safe");
- **tool_false_alarm:** the tool flagged something the pharmacist judges wrong or irrelevant;
- **names_not_linked:** names the tool could not link to a generic;
- **ui_problem:** anything slow, confusing or interrupted (including the idle clear).

## Reporting
Counts with n, per category, and the two timing columns side by side (median and range). With 5 to 10 checks do not state a percentage as a finding. State the limits: few checks, willing pharmacists, one place. Say who took part by role, not by name, unless they agree.

## Sign-off
| Step | Name | Date |
|---|---|---|
| Pharmacists agreed to take part | PENDING | |
| Sessions held (real n) | PENDING | |
| Log checked | PENDING | |
