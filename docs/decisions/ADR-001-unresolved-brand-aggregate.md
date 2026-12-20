# ADR-001: Store unresolved brand names from counter checks (aggregate only)? (L2.5)

**Status: PROPOSED. Not approved. Nothing is built, nothing is stored.** Approver: PENDING · date: PENDING.
If it is not approved, today's behaviour stays: the counter stores numbers only.

## Question
At the counter, a pharmacist types names the system cannot link to a generic. Those names show as "not checked" and are then forgotten. Should the system keep a count of them, with no user and no customer, so the brand mapping can be extended where real pharmacies actually miss?

## Facts (from the dev branch)
- `POST /api/counter/check/` returns unresolved typed names in `not_checked`. The `CounterCheck` row keeps only numbers (medicine count, pairs found, highest severity, duplicate yes/no, milliseconds, the staff user). The model says so in its docstring: "there is nothing in this table to leak".
- The counter screen shows a "no names are saved" badge and the staff dashboard says "Counts only. No medicine names are kept." Approving option B makes both statements false unless they are changed first.
- The brand sheet is a draft: 109 rows, all `verified=false`. The loader refuses a row without a source reference and access date and never sets `verified=true` (`rule.md` §6). `rule.md` §1: never invent or auto-fill a brand match.
- A typed field can hold personal data by mistake (a customer's name, a phone number).

## Options

| | A. Keep storing nothing | B. Store normalised name + count only | C. B, but only for pharmacies that opt in |
|---|---|---|---|
| Stored | nothing new | one row per normalised unresolved name: `name`, `count`, `first_day`, `last_day`. **No user, no pharmacy id, no time of day, no list it came with** | same as B, plus an opt-in flag per pharmacy account |
| Privacy | strongest | risk: personal text typed by mistake lands in `name`. Needs guards (below) | same risk, smaller population, explicit consent |
| Brand mapping | grows only from the team's own sheets | grows toward what pharmacies really type | same, slower |
| UI text | unchanged | **must change** ("no names saved" becomes untrue) | must change for opted-in accounts only |

## Proposed choice (for the Lead and supervisor to accept or change): B with guards, after the UI text is changed
Guards, all required:
1. Normalise with the resolver's own `_key`. Reject (never store) a string that is longer than `<FILL>` characters, contains 5 or more digits in a row, contains `@`, or contains more than 4 words.
2. Store only names that the resolver returned as `unresolved` (never `fuzzy` hints, never anything linked).
3. No user id, no IP, no timestamp finer than a day, no link to the other medicines in the check.
4. Report only names seen at least `<FILL>` times; below that they exist but are never shown.
5. Delete rows not seen for `<FILL>` days.
6. Staff admin can export the list; nobody else can read it.
7. Tests that prove: nothing but the normalised name and the counts is written; a name with a digit run or `@` is dropped; no field links a row to a user or to another medicine.
8. Change the counter badge, the dashboard hint, the Trust Center and `rule.md` §3 **before** the first row is written.

## How it would feed the brand collection pipeline (only after approval)
Aggregated names (above the threshold) become a worklist for the pharmacist. The pharmacist supplies the generic, strength and a **source with access date** for each name. Those rows go through `load_brand_mappings` as `verified=false`, and are verified only when a pharmacist signs the row. **Nothing is added to the mapping automatically from the counts.** The count says "this name is often missing", never "this is the mapping".

## What this decision does not cover
Storing customer lists, per-user logs, or any link between a name and a person. Those stay out.

## Decision record
| Role | Name | Date | Decision (approve B / approve C / reject) |
|---|---|---|---|
| Lead | PENDING | | |
| Supervisor | PENDING | | |
