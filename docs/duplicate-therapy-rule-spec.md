# Duplicate-therapy rule spec (L1.1, L1.2, L1.5)

**Status: DRAFT. Every wording line below is `PENDING` until a named pharmacist signs it.** No line here has been reviewed yet.
Nothing in this file says a medicine is safe, gives a dose, or gives a maximum dose. Do not add any.

Read with: `rule.md` §1 (never certain without a source, never dosing), `backend-design.md` (duplicate group shape),
`apps/drugs/duplicates.py` (the one grouping function), `apps/analysis/notices.py` (fixed family templates, same style as `ALERT_TEXT`).

---

## 1. What exists today (read from the dev branch)

| Piece | Today |
|---|---|
| Grouping | `group_duplicates`: same `drug_id` entered 2+ times. Entries without a drug link never count. The same medication id twice is one entry. One function for the analysis result, the medication-entry hint and the counter check. |
| Kinds | **Built (follow-up update).** `kinds` on every group: `same_entry`, `different_brand`, `different_strength` (section 3). |
| Strength | Carried per entry (`strength` field, or a number with a unit written in the name). Used only to tell the kinds apart. |
| Mapping certainty | **Built.** `certainty` on every group: `confirmed` only if every entry is a generic name or an exact brand match on a verified row (`duplicate_certainty`, re-read from the brand table each time, so verifying a row changes the tier at once). |
| Wording | Built in the app as **drafts pending sign-off** (section 6): staff card, entry-time warning, counter result and slip heading, patient card line, family notice. Each has a plain and a "possible" version. |
| Data | All 109 rows of `data/brands/brand_mapping.csv` are `verified=false`. |

The kinds (section 3) and the two certainty tiers (section 5) are built; section 9 lists what was done and what is left. The wording is in the app but **not signed off**: a pharmacist can still change any line.

## 2. Terms

- **Entry**: one row of a medicine list (a medication row, a run-snapshot row or one counter item).
- **Linked entry**: an entry that has a `drug_id`. Only linked entries can be part of a duplicate.
- **Same name**: equal after the resolver's own normalisation (`_key`: lower case, NFKC, punctuation to space, spaces collapsed; form words such as "tablet" ignored as the resolver ignores them).
- **Strength conflict**: both entries have a strength that parses (`_parse_strength`, units normalised to mg, so `0.5 g` equals `500 mg`) and the two values differ. A missing strength is **not** a conflict.

## 3. The three kinds (L1.1)

A *pair* of linked entries with the same `drug_id` gets exactly one of these, checked in this order:

| # | Kind (`kind`) | The pair is | In plain words |
|---|---|---|---|
| 1 | `different_strength` | same generic and a strength conflict (names may be the same or differ) | The same generic is listed with more than one strength. |
| 2 | `same_entry` | same generic, **same name**, no strength conflict | The same entry is listed twice. |
| 3 | `different_brand` | same generic, **different names**, no strength conflict | One generic is listed under more than one brand (or a brand and its generic name). |

A group's `kinds` is the **union over its pairs**, in the order `same_entry`, `different_brand`, `different_strength`. A group of three entries can carry several kinds; each kind present gets its own fixed line. (Lead decision D1: no single "primary" kind, so nothing is hidden.)

**Not a duplicate, ever:**
1. an entry with no drug link (unresolved, a spelling hint nobody confirmed, a gap): a guess must not become a claim;
2. two **different generics**, however alike the brand names look: that is a look-alike, not a duplicate;
3. the same medication id seen twice: it is one entry;
4. (limitation, not a rule) combination products and a second form of the same medicine stored as a separate drug row are **not detected** (see `data/brands/README.md`: combinations are not supported; the loader keeps some formulations as separate drug rows). Say so in docs and the Trust Center; do not claim coverage.

A repeated medicine can be intentional. Wording never says "error" or "mistake"; it says "please check".

## 4. Never in a duplicate line (for every audience)

No dose, frequency, maximum dose, duration; no "safe", "fine", "OK", "normal"; no "stop", "start", "increase", "reduce", "skip", "switch" about a medicine; no strength **values** (the strength kind only says "more than one strength"); no brand names outside the staff view; at most one generic name per line; no diagnosis. Each line is a fixed template (like `ALERT_TEXT`): the only variable is the generic name, and only where the audience may see it. All lines below were run through the repo's own `contains_dosing_language` and `claims_safety`; that proves the style rule, **not** that the clinical meaning is right (that is the sign-off).

## 5. Certainty policy (L1.2)

**Verified** here means the link from what was typed to the generic is not a guess:

| How the entry reached its generic | Tier of that entry |
|---|---|
| Exact brand match **and** `BrandMapping.verified = true` (a pharmacist/mentor reviewed the row) | confirmed |
| Entered as the generic name itself (no brand mapping involved) | confirmed (Lead decision D2) |
| Exact brand match, `verified = false` | **possible** |
| Spelling (fuzzy) match, even after a person tapped to confirm it | **possible** |

**A group is `confirmed` only if every one of its entries is confirmed.** One `possible` entry makes the whole group `possible`.

| Tier | Say | Where |
|---|---|---|
| `possible` | "Possible duplicate" + "check the pack" | staff view, counter result |
| `confirmed` | plain, simple language, still "please check with the prescriber" | staff view, counter result |
| either | "talk to the doctor", no brand, no strength | patient card, family notice, print slip |

Today every brand row is unverified, so **every brand-based duplicate is `possible` until a pharmacist reviews rows.** That is the honest state, not a bug.

## 6. Fixed wording (BN / EN) with sign-off

`{g}` = the generic name. Sign-off columns stay empty until a person fills them. A line is shown to users only after `Decision = approved`.

### 6.1 Staff view (doctor / pharmacist), confirmed tier

| Kind | EN | BN | Reviewer · role · date · decision |
|---|---|---|---|
| `same_entry` | `{g} is entered more than once under the same name. Please check with the prescriber.` | `{g} একই নামে তালিকায় একাধিকবার আছে। প্রেসক্রাইবারের সাথে যাচাই করুন।` | PENDING |
| `different_brand` | `{g} is entered under more than one brand name. Please check with the prescriber.` | `{g} একাধিক ব্র্যান্ডের নামে তালিকায় আছে। প্রেসক্রাইবারের সাথে যাচাই করুন।` | PENDING |
| `different_strength` | `{g} is entered with more than one strength. Please check with the prescriber.` | `{g} একাধিক মাত্রায় তালিকায় আছে। প্রেসক্রাইবারের সাথে যাচাই করুন।` | PENDING |

Term check for the pharmacist: in BN the app already uses "মাত্রা" for the strength field; it can be read as "dose". Alternatives: "স্ট্রেংথ" / "পাওয়ার". Pharmacist picks one.

### 6.2 Staff view, possible tier (one line for all kinds)

| EN | BN | Reviewer · role · date · decision |
|---|---|---|
| `Possible duplicate: {g} may be in this list more than once. The brand match is not verified, so please check the pack.` | `সম্ভাব্য ডুপ্লিকেট: {g} তালিকায় একাধিকবার থাকতে পারে। ব্র্যান্ডের মিলটি যাচাই করা নয়, তাই প্যাকেট দেখে নিন।` | PENDING |

### 6.3 Print slip (customer)

| Tier | EN | BN | Reviewer · role · date · decision |
|---|---|---|---|
| confirmed (heading, then `{g}`) | `Same medicine listed more than once` | `একই ওষুধ একাধিকবার লেখা হয়েছে` | PENDING (EN is the line in the app now) |
| possible (heading, then `{g}`) | `Possible duplicate: check the pack` | `সম্ভাব্য ডুপ্লিকেট: প্যাকেট দেখে নিন` | PENDING |

The slip footer (talk to your doctor) is in `counter-mode.md`.

### 6.4 Family notice and patient card, possible tier

Confirmed tier = the lines already in `apps/analysis/notices.py` (unchanged).

| Where | EN | BN | Reviewer · role · date · decision |
|---|---|---|---|
| family notice, with name | `The same medicine ({g}) may appear more than once in the list. Please talk to the doctor about this.` | `একই ওষুধ ({g}) তালিকায় একাধিকবার থাকতে পারে। বিষয়টি নিয়ে চিকিৎসকের সঙ্গে কথা বলুন।` | PENDING |
| family notice, no name / patient card | `The same medicine may appear more than once in the list. Please talk to the doctor about this.` | `একই ওষুধ তালিকায় একাধিকবার থাকতে পারে। বিষয়টি নিয়ে চিকিৎসকের সঙ্গে কথা বলুন।` | PENDING |

## 7. Decisions and open questions (not assumed)

| # | Question | Lead's working choice | Who confirms |
|---|---|---|---|
| D1 | One line per kind present, or one "primary" kind? | One line per kind present. | pharmacist |
| D2 | Is an entry typed as the **generic name** `confirmed` even though no brand row is verified? | Yes: no brand mapping is involved. | pharmacist |
| D3 | For `same_entry` (the same typed name twice) should the tier ignore mapping certainty, since the repeat is certain even if the generic is wrong? | No: keep one rule for all kinds (conservative). Revisit if pharmacists find it noisy. | pharmacist |
| D4 | Should a `possible` duplicate trigger the family alert e-mail? See `family-alerts.md` Q3. | Not decided. | clinician |
| D5 | BN term for strength (6.1). | Not decided. | pharmacist |

## 8. Wording and policy sign-off

| Item | Name | Role | Date | Decision (approved / changed / rejected) | Notes |
|---|---|---|---|---|---|
| Kinds and non-duplicates (sections 3, 4) | PENDING | | | | |
| Certainty tiers (section 5) | PENDING | | | | |
| Lines 6.1 to 6.4 | PENDING | | | | |

## 9. Implementation status

Done (follow-up update):
- `group_duplicates` returns `kinds` and `certainty`; the certainty check is injected (`apps.drugs.services.duplicate_certainty`) so the grouping stays pure. Used by the analysis result, the medication list, the counter check, the patient card and the family notice.
- A name is read like the resolver reads it; a strength counts only from the `strength` field or as a number **with a unit** inside the name ("Vitamin B12" is not a strength). A missing strength is never a conflict.
- Staff card, entry-time warning, counter result, slip heading, the "same medicine x N" badge (review screen and patient detail), patient-card line and family notice each have a plain and a "possible" wording. The medication list endpoint returns `duplicate_certainty` per row for the patient-detail badge.
- The Resolver trace reports `duplicate_groups=N` (count only).

Not done:
- Pharmacist sign-off of every line (section 6) and of D1 to D5.
- Whether a `possible` duplicate should send the family alert e-mail (D4, `family-alerts.md` Q3): today any duplicate still alerts.
- Real numbers: `run_duplicate_eval` exists (`duplicate-test-set-guide.md`) but needs the pharmacist's set.

## 10. Class overlap (L1.5, Phase 2, optional, NOT built)

Idea (from the task list): two medicines of one class, for example two PPIs, may overlap although they are different generics.

Rules before any code:
1. **Source table first.** `data/classes/class_overlap_template.csv` (header only, empty on purpose). A row is `class_id`, `class_name`, `member_generic`, `source`, `source_ref`, `source_accessed`, `reviewed_by`, `reviewed_on`, `verified`. No class name, member or source may be written by the team: they come from a pharmacist and cite a source. A row without `source_ref` and `reviewed_by` is not loaded.
2. **Own label: "class overlap".** Never the word "duplicate". Lower certainty than a duplicate: it is "may belong to the same group", never "the same medicine".
3. **Appears only if** both generics are verified members of the same class. Otherwise nothing is shown (no hint, no guess).
4. **No family alert e-mail** in Phase 2 (Lead decision D6, clinician to confirm). It can show on the staff view and the counter result only.
5. It never replaces or hides an interaction finding; both show independently. No dosing, no "safe".

Draft lines (PENDING; `{a}`, `{b}` generics, `{c}` the class name taken from the verified table):

| EN | BN | Reviewer · role · date · decision |
|---|---|---|
| `Class overlap: {a} and {b} may belong to the same drug group ({c}). This is not the same medicine twice. Please check with the pharmacist or doctor.` | `ক্লাস ওভারল্যাপ: {a} ও {b} একই ওষুধ-গোষ্ঠীর ({c}) হতে পারে। এটি একই ওষুধ দুইবার নয়। ফার্মাসিস্ট বা চিকিৎসকের সাথে যাচাই করুন।` | PENDING |

Limitation to state when built: only classes in the verified table are covered; a missing class is not "no overlap".
