# API contract v0.2, CORRECTED against the real code (replaces the 27 Nov draft)

The 27 Nov draft was written without seeing the repo: its paths and JSON shapes were wrong. This version is taken from the code.
Prefix `/api/`. Errors on clinical endpoints: `{"error": {"code", "message", "details"}}` or `{"detail", "code"}` as in each view.

## Already existing (do not rebuild)
- Auth: `POST /auth/register/` (email, password, display_name, role in `doctor|pharmacist`, preferred_language), `/auth/login/`, `/auth/social/<provider>/` (id_token, ...), `/auth/verify-email/`.
- Doctor side family links: `GET|POST /patients/{patient_pk}/family/` (POST: email, relationship, display_name?, consent_id?; returns link + `invited`), `/patients/{patient_pk}/family/{id}/` (detail/unlink). Link fields: `id, family_user_id, family_email, family_display_name, relationship, consent_id, is_active, access_active`.
- Family side: `GET /family/patients/` -> `{count,next,previous,results:[{patient_id, patient_code, relationship, has_analysis, highest_severity, needs_review, last_updated, consent{scope,granted_by,granted_at}}]}`;
  `GET /family/patients/{id}/summary/` -> `{patient_id, patient_code, relationship, read_only, has_analysis, alert{level,needs_review,message_bn,message_en}, talk_to_doctor_bn, talk_to_doctor_en, medicines[], last_updated, consent, disclaimer_version, disclaimer{version,text_en,text_bn}}`.
  So #9 is a FRONTEND fix: `parseFamilySummary` must read `alert.level`, `alert.message_bn/en`, `talk_to_doctor_bn/en`, not invented keys.
- Scan: `POST /prescriptions/scan/` (multipart `patient_id`, `image`) -> 202 `{scan_id,status,idempotent_replay,retain_until}`; poll `GET /prescriptions/scan/{id}/` (drafts when `extracted`); `PATCH /medications/{id}/`.
- Eval (admin only): `POST /eval/run/`, `GET /eval/runs/`, `/eval/runs/{id}/`, `/eval/dashboard/`.

## Changed / new
1. **Scan mode (#4):** `POST /prescriptions/scan/` gains optional multipart field `mode` = `prescription` (default) | `strip`. Invalid -> 400 on `mode`. Response and draft shape unchanged; errors reuse `not_a_prescription`, `no_medications_found`, ... See `docs/handoff-strip-mode.md`.
2. **Usage (#5):** inside `AgentTrace.tool_calls` an agent that called a model has one extra object:
   `{"tool":"llm_usage","calls":1,"input_tokens":812,"output_tokens":240,"cost_usd":null|0.0012,"unpriced_calls":0,"calls_without_token_counts":0,"models":["cloud:<model>"]}`. Frontend: optional display, must not break if absent.
3. **Public eval summary (#1), Backend:** `GET /eval/public-summary/` (no auth, read-only). Reads the latest completed EvalRun per kind/split and returns ONLY aggregates: `{generated_at, pairs:{n, recall, precision, reviewed, unreviewed_n}, brands:{n, accuracy}, caveats[]}` using the existing `{k,n,value,ci95}` rate objects; never per-case rows, never dev details. `reviewed` is true only if every case has `reviewed_by`.
4. **Register role (#11), Backend:** add `family` to `REGISTERABLE_ROLES` only with the #12 guard; social login needs a role parameter for first sign-in.
5. **Email dedupe (#13), Backend:** `RegisterSerializer.validate_email` currently checks exact lowercase only; add `email_canonical` (lowercase; gmail/googlemail: strip dots and `+tag`) with a unique constraint across roles; code `email_taken` stays.

Open for Backend/Frontend to confirm: family-link unlink method on `/patients/{id}/family/{id}/`; whether the interaction-check endpoint (`apps/drugs/interaction_views.py`) accepts a call without a patient for Quick Check (#3).
