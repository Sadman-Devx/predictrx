# PR note: `feature/backend-accounts-family` (Backend)

Branch: `feature/backend-accounts-family`  ·  Owner: Backend  ·  Tasks done: #13 (Fri 27 Nov to Sun 29 Nov), #11, #12, #1 endpoint, #4 scan view, #6
Not done: **#7** (optional, first in the cut order: see "Decision needed")

## New or changed endpoints
- `POST /api/auth/register/`  request `{email, password, display_name, role, preferred_language}`: `role` now also accepts `"family"`. Duplicate mailbox (case, Gmail dots, `+tag`, `googlemail.com`) -> 400 `email_taken` (same code as before).
- `POST /api/auth/social/<provider>/`  request adds optional `role` (`doctor` default | `pharmacist` | `family`), used only when the sign-in creates the account. Family needs a provider-verified email: Facebook -> 403 `email_not_verified`.
- `POST /api/auth/login/`  response unchanged; a **family** account with an unverified email is now always refused: 403 `email_not_verified` (clinicians: still governed by `REQUIRE_EMAIL_VERIFICATION`).
- `GET /api/eval/summary/` (new, public, no auth, read-only)  response `{generated_at, pairs:{dev|test: block|null}, set, guardrail_audit}`. Same block fields as `/api/eval/dashboard/`, minus the per-case table (`cases` removed, `cases_hidden: true`). No run history.
- `POST /api/prescriptions/scan/` (multipart)  request adds optional `mode` = `"prescription"` (default) | `"strip"`. Response adds `mode`. `GET /api/prescriptions/scan/{id}/` response adds `mode`. The same image in a different mode is a new scan (dedupe is per mode).

## New fields / env vars / commands
- `User.email_canonical` (unique, derived in `save()`), `UserManager.find_by_email()`.
- `PrescriptionScan.mode`.
- No new env vars. No new management commands.

## New files (backend)
`accounts/email_canonical.py`, `evaluation/public_summary.py`, `tests/test_email_canonical.py`, `tests/test_family_accounts.py`, `tests/test_public_eval_summary.py`, `tests/test_scan_mode.py`, `loadtest/k6-smoke.js`, `loadtest/README.md`, `loadtest/.gitignore`.

## Migrations
- `accounts/0004_user_email_canonical`: adds a nullable column. Touches `accounts_user`.
- `accounts/0005_backfill_email_canonical`: fills it, **stops with a list if two existing users are the same mailbox** (deletes/merges nothing).
- `accounts/0006_user_email_canonical_unique`: required + unique.
- `clinical/0004_prescriptionscan_mode`: adds a column with a default. Touches `clinical_prescriptionscan`.
- Run the duplicate check on the real data BEFORE merge day.

## Existing tests I changed on purpose (behaviour changed by #11 / #12)
- `tests/test_accounts.py`: `family` removed from the "cannot self-register" list.
- `tests/test_email_verification.py`: `test_family_and_admin_are_exempt` -> `test_admin_is_exempt` (family is no longer exempt).

## Other changed files
`accounts/{models,serializers,social,services,views,password_reset}.py`, `patients/{services,family}.py`, `clinical/{models,serializers,services,runner,views}.py`, `evaluation/{views,urls}.py`, `.github/workflows/ci.yml` (adds `manage.py check`, `makemigrations --check`, an eval-tests step, coverage + artifact, and `npm run typecheck` in the frontend job).

## Seams for merge day (roadmap section 5)
| Seam | What Backend did |
|---|---|
| Strip scan (#4) | Field `mode` = `"prescription"` / `"strip"`. `clinical/runner.py` calls `prescription.extract_from_image(data, content_type, mode="strip")` only for strip scans. **Lead's `prescription.py` must accept keyword `mode`** (or change the one call). |
| Public eval summary (#1) | `GET /api/eval/summary/`, shape above. |
| Register role (#11) | Field `role`. |
| Google role (#11) | Same `role` field, on every provider. |
| Duplicate email (#13) | `email_taken`. |
| Family link calls (#10) | Unchanged. |

## Mocks to replace
None on the Backend side.

## Tests added / how to run
```powershell
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
pytest -q tests/test_email_canonical.py tests/test_family_accounts.py tests/test_public_eval_summary.py tests/test_scan_mode.py
pytest -q
```
**None of this was run** while writing it.

## Known problems / limits
- Nothing here has been executed: not the tests, not the migrations, not the CI file, not the k6 script.
- `evaluation/public_summary.py` imports two private helpers (`_run_block`, `_latest_completed`) from `dashboard.py`, a file no roadmap owner lists. If someone renames them, the public summary breaks.
- Not tested: the scan upload endpoint end to end (it writes a private image file), and what the extractor does with `mode`.
- Login by email is still an exact lowercase match; verify/resend still use `email__iexact` (not in the roadmap list).
- `LoginSerializer`: family is gated even when `REQUIRE_EMAIL_VERIFICATION=False`. That was my reading of the roadmap checklist ("family with an unverified email cannot log in").
- CI has no coverage threshold: measure the baseline first.
- k6 numbers are throttled by the API's per-IP rate limits (see `loadtest/README.md`).

## Decision needed (#7, optional)
ATC field + FHIR export needs choices the roadmap does not make: what the export contains (a patient's medication list? the drug table?), the FHIR resource types, and where ATC codes come from. Tell me those and I will write it; otherwise it stays cut.
