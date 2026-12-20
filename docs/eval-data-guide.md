# Eval data guide (tasks #1, #2)

Three separate sets, three separate loaders. Nothing here may be invented: every label needs a real source and a real reviewer.

## 1. Drug pairs: `data/fixtures/eval_cases.csv` (existing format)
Columns: `drug_a,drug_b,expected_severity,rationale_ref,reviewed_by,split` (use GENERIC names, e.g. `acetaminophen`).
Load: `python manage.py load_eval_cases --path data/fixtures/eval_cases.csv --dry-run`, then without `--dry-run`.
What the loader enforces (do not work around it):
- every row needs `rationale_ref` (an independent source) and `reviewed_by`; rows citing DDInter or openFDA are refused for the test split (circular);
- the split comes from a stable hash unless the file gives one; loaded cases are never moved or re-labelled;
- `expected_severity` is `none|minor|moderate|major`; `none` rows are what makes precision measurable. The set needs real `none` cases.
The current 7 rows are provisional (`reviewed_by` empty, source notes say "pharmacist review required"). Keep them dev-only until a reviewer signs.

The reviewed set is `data/fixtures/eval_cases_reviewed.csv` (55 rows, `reviewed_by` = three DIU Pharmacy
students; the team confirmed on 2026-12-20 that each label was reviewed — the audit workbook
`data/fixtures/1_eval_cases_labelling_filled.xlsx` still carries the original "AI-draft … pharmacist to
confirm" notes column, which the CSV export drops). Loaded 2026-12-20: dev=31, test=24. Known gaps, recorded
at load time: `minor` = 0 in both splits (per-severity numbers unreliable), `none` is thin (dev 2, test 1)
and its 3 sources are weak (GPnotebook, a pharmacist Q&A site, Drugs.com). The 7 provisional rows above are
**not** part of this set and remain unreviewed. `data/fixtures/scratch_check.csv` (`TEST ONLY` plumbing rows)
was deleted — it must not be loaded as real labels.
`eval_pair_candidates.csv` is only a worklist of 40 pairs whose drugs exist in the seed list (30 likely interactions, 10 likely "none"). It has **no labels**; the reviewer assigns `expected_severity` and the source. Drop any pair the reviewer cannot source. Target 40-60 labelled rows with a real mix of labels.

## 2. Brand resolution: `data/fixtures/eval_brands.csv` (existing format)
Columns: `brand_name,strength,expected_generic,reviewed_by`. Use brands that are NOT in `data/brands/brand_mapping.csv` (otherwise you test your own lookup; the report shows `exact_lookup_share`). Include some `unresolved` rows. Run: `manage.py run_eval --brands data/fixtures/eval_brands.csv --show-errors`.

### Renova (#2)
`brand_mapping.csv` says Renova 500mg = ibuprofen; a secondary MedEx listing says paracetamol (`brand_mapping_review.csv`, 2026-11-17). Do not pick one by guessing. Until a primary product source (manufacturer or regulator record) is in `source_ref` with `source_accessed` and a reviewer signs: keep `verified=false` and leave the row out of any load and out of the eval list. Then correct `generic_name`, fill `source_ref`/`source_accessed`, and only then `verified=true`.

## 3. Scan reading: `data/fixtures/eval_scans.csv` (new, header in `eval_scans_template.csv`)
Columns: `image_file,expected_medicines,legibility,split,mode,reviewed_by,source_ref`.
- `expected_medicines`: what the reviewer reads on the photo, `|` separated (brand or generic as printed).
- `legibility`: `clear|partial|poor`, decided from the photo BEFORE any run. `mode`: `prescription` (default) or `strip`.
- Images: no patient name, phone or ID visible; keep them outside git (`--images-dir`).
- Aim for enough `poor` and `partial` images to say something per slice; the report prints n and a 95% interval for each.
Run dev: `manage.py run_scan_eval --path data/fixtures/eval_scans.csv --images-dir <dir> --cases`.
Run test ONCE on merge day: add `--split test --confirm-test --json data/processed/scan_eval_test.json`. It refuses to overwrite that report and refuses unreviewed rows.

## If no reviewer signs by Wed 2 Dec
Leave `reviewed_by` empty, say "unreviewed" in the Trust Center and pitch. Never write a placeholder name.
