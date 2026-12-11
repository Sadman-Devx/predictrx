# Pharmacy counter mode: workflow, slip wording, consistency (L2.1, L2.2, L2.3)

**Status: DRAFT.** The workflow below describes what the dev branch does today. Nothing here records a user test: the test is
in `counter-user-test-protocol.md` and has not been run. Wording stays `PENDING` until a named pharmacist signs.

## 1. Workflow (what exists)

Who: pharmacist, doctor or admin (`IsClinicalStaff`). Where: `/quick-check`. No patient record, no login of a customer.

| Step | What the person does | What the system does |
|---|---|---|
| 1 | Types a medicine, or picks a suggestion from the list | Resolves it with the same `resolve_brand` as the rest of the app. A spelling match shows as a hint and needs an explicit tap |
| 2 | Adds up to 10 medicines (`COUNTER_CHECK_MAX_ITEMS`). Needs at least 2 rows that have a generic | Rows without a generic stay in "not checked" |
| 3 | Presses Check (or Ctrl+Enter) | `POST /api/counter/check/`: database only, no LLM, throttle `300/hour`, `no-store` |
| 4 | Reads the result | Known interactions (severity, source), pairs with no record (never worded "safe"), repeated generics, "not checked" rows |
| 5 | Prints the slip (BN and EN) | Generic names only, date, no customer data |
| 6 | Presses New customer | Clears the screen. The screen also clears itself after 120 s idle (warning for the last 15 s) |

What is stored: one `CounterCheck` row of numbers (medicine count, pairs found, highest severity, duplicate yes/no, milliseconds, the staff user). No medicine name, typed text, drug id or customer.

Unresolved typed names are **not stored** today. Whether to count them is `decisions/ADR-001-unresolved-brand-aggregate.md` (proposed, not approved).

### 1.1 What to watch in the pharmacist test (questions, not findings)

- Does a pharmacist need more than 2 minutes between entering and reading? Where do they hesitate?
- Do they understand "no record found" as "not known", or as "fine"?
- Does the idle clear interrupt a real customer conversation?
- Which names do they type that the system cannot link, and how often?
- Do they use the slip, hand it over, or ignore it?

## 2. Slip wording (L2.2)

Rule: generic names only; "talk to your doctor"; a disclaimer; **no dose, no frequency, no "safe", no brand, no strength**.

| Line | EN | BN | In the app now? | Sign-off |
|---|---|---|---|---|
| Title | Medicine check slip | ওষুধ যাচাই স্লিপ | yes, unchanged | PENDING |
| Medicines | Medicines checked (generic names) | যাচাই করা ওষুধ (জেনেরিক নাম) | yes, unchanged | PENDING |
| Interactions | Known interactions found | পাওয়া জানা ইন্টারঅ্যাকশন | yes, unchanged | PENDING |
| No record | No interaction record was found for the pairs checked. This does not mean the combination is safe. | যাচাই করা জোড়ার কোনো ইন্টারঅ্যাকশন রেকর্ড পাওয়া যায়নি। এর মানে এই নয় যে মিশ্রণটি নিরাপদ। | yes, unchanged | PENDING |
| Duplicate (confirmed) | Same medicine entered more than once | একই ওষুধ একাধিকবার লেখা হয়েছে | yes, unchanged | PENDING |
| Duplicate (possible) | Possible duplicate: check the pack | সম্ভাব্য ডুপ্লিকেট: প্যাকেট দেখে নিন | yes, **added in the follow-up update** (heading used when any repeated group is only "possible") | PENDING |
| Not checked | Not checked | যাচাই করা হয়নি | yes, unchanged | PENDING |
| **Footer** | **Please talk to your doctor before changing any medicine.** | **কোনো ওষুধ পরিবর্তন করার আগে অনুগ্রহ করে চিকিৎসকের সঙ্গে কথা বলুন।** | **changed in this update** (was: ask a doctor or pharmacist). Same sentence as the family summary's `TALK_TO_DOCTOR` | PENDING |
| Disclaimer | Decision support only. A pharmacist or doctor decides. | শুধু সিদ্ধান্ত-সহায়ক। সিদ্ধান্ত নেন ফার্মাসিস্ট বা ডাক্তার। | yes, unchanged | PENDING |

Open for the pharmacist: the slip disclaimer is shorter than the canonical `DISCLAIMER_EN/BN` that the API returns ("Decision support only. Not a diagnosis. Please consult a qualified clinician."). Keep the short slip line, or use the canonical one?

Slip sign-off: name `PENDING` · role · date · decision.

## 3. Consistency with the full analysis (L2.3)

The counter must never tell a different story from the full pipeline for the same list. `backend/tests/test_counter_consistency.py` runs both on the same synthetic drug list (the real LangGraph pipeline with the drug tools called directly, no MCP server, no LLM) and compares:

1. the same pairs were looked at;
2. the same severity for every pair with a record; `unknown` for every pair without one;
3. the same duplicate groups (generic and entry count);
4. the same overall level (counter "no record" = analysis `unknown`).

Allowed to differ (and why): the analysis can add a `label_only` finding from label text (RAG), severity `unknown`, where the counter says `no_record`; evidence wording, confidence, verification status, summary and trace exist only in the analysis. The test file is written against the backend as it is; it has **not been run**.

## 4. Sign-off

| Item | Name | Role | Date | Decision |
|---|---|---|---|---|
| Workflow (section 1) | PENDING | | | |
| Slip wording (section 2) | PENDING | | | |
