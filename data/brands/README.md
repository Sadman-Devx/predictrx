# Brand → generic sheet (owner: Docs/QA)

Fill `brand_mapping.csv` (copy `brand_mapping_template.csv`). Load it with `python data/pipeline/load_brands.py`.
**Do not commit real-looking rows you have not sourced.** Every row must be traceable.

| Column | Required | Meaning |
|---|---|---|
| `brand_name` | yes | the name as printed/used locally, e.g. the box or prescription text |
| `strength` | no | e.g. `500mg` (write it without spaces) |
| `dosage_form` | no | tablet / capsule / syrup … |
| `generic_name` | yes | must already exist in the Drug table (US/openFDA name or a known alias, e.g. `acetaminophen` or `paracetamol`) |
| `source` | **yes** | concise source label, such as a regulator registry or manufacturer product information |
| `source_ref` | **yes** | exact URL or stable record/document reference that supports this row |
| `source_accessed` | **yes** | date that reference was checked, in `YYYY-MM-DD` format |
| `verified` | no | `true` ONLY after a pharmacist/mentor reviewed the row (default `false`) |
| `confidence` | yes | 0–1: your confidence in the row; decide a simple rule with the pharmacist and write it here |

Rules: one row per brand+strength+form; combination products (several active ingredients) are **not** supported
yet — leave them out and list them in a separate sheet for later. The loader rejects rows without traceable
references and does not load any rows if validation fails (unless `--skip-bad` is explicitly supplied).

As of 2026-12-20 `brand_mapping.csv` holds 40 sourced rows (every row: a MedEx secondary listing in
`source_ref`, accessed 2026-12-07, confidence 0.60 except Naprosyn 0.90), all loaded with `verified=false`.
Admin/mentor verification is still pending for every row — MedEx is a secondary source, so verify against a
pack/manufacturer source before trusting a row as verified. The collection workbook
`brand_mapping_medex_final_v2.xlsx` is kept here as the audit trail (it carries the `checked_by` history the
CSV has no column for). Of the original 109 sheet rows, 68 still have no `source_ref` (24 of them were marked
`verified=true` in the sheet); those rows were not exported or loaded. Do not replace missing references with
guessed URLs or a generic source label. The Tramadol row (brand name = generic name) was omitted from the CSV.

## Review status

`brand_mapping_review.csv` is a row-by-row cross-check of the draft against the user-provided DGDA generic,
dosage-form, and strength list. That list has no brand or manufacturer field, so a match does **not** verify
brand identity, market availability, or the brand-to-generic association. The review CSV is not a loader input.

One discrepancy stays open: the draft said Renova 500 mg = ibuprofen, while the secondary MedEx listing says
paracetamol. The CSV now uses the canonical generic `acetaminophen` for that claim (the literal alias
`paracetamol` is ambiguous in the Drug table), but this is still **not** a primary-source decision — keep the
row unverified until a manufacturer/pack source confirms it in Django admin. Every mapping still needs
pharmacist/mentor review before it can be marked verified.
