# Duplicate-therapy test set: how to collect it (L1.3)

**The scenarios come from a pharmacist. The team does not write them, and nobody here has written any.**
`data/fixtures/duplicate_cases_template.csv` is a header only. The finished file is `data/fixtures/duplicate_cases.csv`.
`backend/tests/test_duplicate_cases_file.py` refuses a row that has no pharmacist name, no source or no date.

Why: the test set must be independent of the code and of the data the system retrieves from (`rule.md` §2). A set written by the person who wrote the matching logic only proves the logic agrees with itself.

## 1. What to ask the pharmacist for

30 to 40 medicine lists, as patterns from their own experience or from a published source they name. **No real patient, no real prescription, no photo** (`rule.md` §3). For each list, the pharmacist states what the right answer is.

Suggested mix (a plan for the pharmacist to change, not a fact). Total 30 to 40:

| `scenario_type` | What it is | Expected | Suggested count |
|---|---|---|---|
| `multi_brand_same_generic` | two or more brands of one generic in one list | a duplicate group, kind `different_brand` | 8 to 10 |
| `same_entry_twice` | the same brand written twice | a group, kind `same_entry` | 4 |
| `same_generic_different_strength` | one generic in two strengths | a group, kind `different_strength` | 4 |
| `lookalike_different_generic` | names that look or sound alike but are **different generics** | **no** group | 8 to 10 |
| `no_duplicate` | an ordinary list with no repeat | no group | 3 to 4 |
| `unresolved_or_fuzzy_entry` | a list with a name the system cannot link (or only matches by spelling) next to a name that would repeat if it were linked | no group (the entry stays "not checked") | 3 |
| `known_limit` (optional, at most 5) | a repeat the pharmacist knows is real but the system is documented not to catch (combination product, a second form of one medicine) | reported **separately**, never mixed into recall | 0 to 5 |

The look-alike rows matter most: they measure false alarms, the thing that would make staff stop trusting the tool.

## 2. File format (one row per list)

| Column | Meaning |
|---|---|
| `case_id` | unique, e.g. `dup-001` |
| `scenario_type` | one value from the table above |
| `medications` | entries separated by `\|`; each is the text as written, optionally `name@strength` (e.g. `Name A@500 mg`) |
| `expected_duplicate_generics` | generic names that should form a group, separated by `\|`; empty if none |
| `expected_kinds` | one `generic:kind` per expected generic, several kinds joined by `+`, entries separated by `\|`. Kinds: `same_entry`, `different_brand`, `different_strength` |
| `source_ref` | where the pharmacist's scenario comes from (their worksheet id, or the published source). Required |
| `reviewed_by` | the pharmacist's name. Required. Not the author of the code |
| `reviewed_on` | ISO date, e.g. `2026-12-20` |
| `split` | `dev` or `test`, fixed **before** anyone looks at results. The `test` rows are scored once |
| `notes` | free text (optional) |

Negative scenarios must have empty `expected_duplicate_generics` and `expected_kinds`.

## 3. Rules for the file

1. No row without `reviewed_by`, `source_ref`, `reviewed_on`. No placeholder names such as "pharmacist".
2. Brand names should be names the pharmacist really sees. If a brand is not in the system's brand table, the case still stays: it measures how often a real list cannot be linked (an `unresolved` outcome is reported, not hidden).
3. Do not add a case because the code gets it right or wrong. Do not edit a case after scoring; add a new one and say why.
4. Keep the pharmacist's original worksheet outside git if it carries anything personal.

## 4. How the result is reported

State **n next to every number** (`rule.md` §1). Report separately: recall on the positive scenarios (overall and per kind), false-alarm rate on the negative scenarios (especially look-alikes), the share of lists that could not be linked, and `known_limit` rows on their own. With 30 to 40 lists the intervals are wide; say so. Fill the row in `model-card.md` §4 only from a recorded run.

The scorer is built: `python manage.py run_duplicate_eval --path data/fixtures/duplicate_cases.csv` (dev split by default; `--split test --confirm-test --json <file>` reports the test split once and refuses to overwrite). It runs every list through the same `resolve_brand`, `group_duplicates` and certainty check as the app, so the numbers describe the brand table of the database it runs against: load it first and say which one in the report. It has been tested only on synthetic names; it has **not** been run on a pharmacist's set, because that set does not exist yet.

## 5. Status

| Step | Done? |
|---|---|
| Quota plan sent to a named pharmacist | PENDING |
| File received (`duplicate_cases.csv`) | PENDING |
| `split` assigned before scoring | PENDING |
| Shape check passes (`DUPLICATE_SET_COMPLETE=1`) | PENDING |
| `run_duplicate_eval` dev run, then the test split once | PENDING |
