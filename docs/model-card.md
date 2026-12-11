# PredictRx model card and ethics note (draft for 7 Dec)

`<FILL>` = take it from the deployed `.env` or a recorded run. Do not publish placeholders or invented numbers.

## 1. Intended use
Decision support for clinicians and pharmacists: read a prescription or medicine pack photo into a DRAFT list, resolve brands to generics, check interactions against cited sources, and write a plain-language summary. It does not diagnose, prescribe or give doses. Every scanned row is `confirmed_by_user=False` until a person confirms it (Review and Confirm). Family view shows severity and "talk to the doctor" only.

## 2. Agent to model table (from the code)
Model names are never in code; they come from `.env` (see `ai/llm/router.py`).

| Step | Uses an AI model? | Which | Notes |
|---|---|---|---|
| Scan (prescription or strip) | Yes, vision | `<FILL: GEMINI_MODEL / CLOUD_LLM_MODEL / LOCAL_LLM_MODEL actually deployed>` | Local only if `SCAN_VISION_LOCAL=true`. Output is validated, PII-redacted, never auto-saved |
| Resolver | No | Brand mapping table + rules (`resolve_brand`) | Fuzzy matches are hints, never auto-links |
| Clinical Notes | Optional | Local Ollama (`CLINICAL_NOTES_USE_LLM`, default off) | Sensitive text never goes to the cloud |
| Drug Interaction | No generation | Interaction table + RAG retrieval; embeddings from local `<FILL: EMBEDDING_MODEL>` | Severity needs a cited record, else `unknown` |
| Advisory | Optional | `ADVISORY_USE_LLM` (default off; local or cloud); template otherwise | Output accepted only if it keeps drug names and source ids, has no dosing and no "safe" claim |
| Verifier | No | Re-check of every finding + output guardrail | Labels verified / unverified / conflict |

Token and cost per agent appear in the agent trace as a `llm_usage` entry (prices from `LLM_PRICING_JSON`; unknown price shows as unknown; local calls cost 0).

## 3. Data
openFDA labels (public); DDInter 2.0 (non-commercial licence, a stated risk for commercial use); brand sheet `data/brands` (unverified drafts until a reviewer signs, see data/brands/README.md). Eval sets are used for measurement only. No drug-class table is loaded: class overlap (docs/duplicate-therapy-rule-spec.md, Phase 2) is not built.

## 4. Evaluation (fill only from recorded runs; test split reported once)
| Measure | n | Value | 95% CI | Run |
|---|---|---|---|---|
| Interaction detection recall / precision | `<FILL>` | `<FILL>` | `<FILL>` | `<FILL>` |
| Brand resolution accuracy / wrong-resolution rate | `<FILL>` | `<FILL>` | `<FILL>` | `<FILL>` |
| Scan recall / precision (`run_scan_eval`) | `<FILL>` | `<FILL>` | `<FILL>` | `<FILL>` |
| Duplicate-medicine detection recall / false-alarm rate (pharmacist-sourced set, `data/fixtures/duplicate_cases.csv`, `run_duplicate_eval`) | `<FILL>` | `<FILL>` | `<FILL>` | `<FILL>` |

Scan reading by photo legibility (from `run_scan_eval`):
| Legibility | images | recall | precision | scan failed | name error |
|---|---|---|---|---|---|
| clear | `<FILL>` | | | | |
| partial | `<FILL>` | | | | |
| poor | `<FILL>` | | | | |
State n next to every number; small slices have wide intervals.

## 5. Known limitations
Handwriting and poor photos reduce reading accuracy (measure above); a model can misread a name or strength, which is why a person confirms every row. Strip mode copies printed text only and never infers a generic. Interaction coverage is limited to the loaded sources; "no record" is not "safe". Brand mappings are unverified drafts. **Duplicate detection depends on the brand mapping**: it finds the same generic entered more than once only when every entry has a link to a generic, so an unresolved or unmatched name is never counted and a spelling match is only a hint. Because the brand mappings are unverified drafts, a repeat found through a brand name should be checked on the pack; the screens therefore show such a repeat as a "possible duplicate: check the pack" and use plain wording only when every entry is a generic name or a verified brand row (docs/duplicate-therapy-rule-spec.md; wording awaits pharmacist sign-off). Combination products and other forms of the same medicine (a separate drug row) may not be detected. It does not look at doses, and a repeated medicine can be intentional. Counter mode only repeats what the loaded interaction table and the brand mapping contain; "no record" is not "safe". Family alert e-mails say only that there is an update, never what it is. Reviewer status: `<FILL: name, role, date | unreviewed>`.

## 6. Ethics and safety
Human in the loop for every AI output; analysis consent required before an image reaches a model; images are private, short-lived, and deletable; cloud-bound text is PII-redacted; family access needs `family_view` consent and ends on revoke; the family alert e-mail is opt-in per person, default off, with no health detail in it; no dosing, no "safe" claims; no fake reviewer, mentor or NRB contribution; no number without a recorded run.
