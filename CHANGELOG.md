# Changelog

## [Unreleased]
- Fixed `npm run build` (`tsc -b`) failing with 27 type errors in `DashboardCharts.tsx`: `DashboardSummary` in `lib/types.ts` was missing `trend_days`, `analysis_trend` and `severity_distribution`, which the backend already returns. Types only, no behaviour change.
- Public home page: `/` now shows a landing page to a visitor who is not signed in (hero, principles, how it works, features, roles, what it does and what it cannot, sign-in call to action); a signed-in person still gets the dashboard at `/`, and every other address still redirects to `/login`. Frontend only: `pages/Landing.tsx`, `auth/AppGate.tsx`, `styles/landing.css`, `i18n/landing.{bn,en}.json`, new display-size and spacing tokens. Static page, no API calls, no new backend endpoint. Includes a "Technology" section (with a nav link) listing only what README and the requirements/package files confirm. Every claim on it reuses a Trust Center line; the sample card shows structure only (severity "unknown"), no clinical finding.
- Duplicate therapy, part 2: the "same medicine x N" badge says "possible duplicate" when the link is unverified (review screen client-side, patient detail from the new `duplicate_certainty` field on the medication list); `manage.py run_duplicate_eval` scores the pharmacist-sourced set (recall, false alarm incl. look-alikes, kind, unlinked, certainty; test split reported once). Tested on synthetic names only.
- Duplicate therapy follow-up: every duplicate group now carries `kinds` and `certainty` (verified brand row or generic name = confirmed, otherwise "possible duplicate, check the pack"); staff card, entry-time warning, counter result and slip heading, patient card line and family notice follow the tier. Counter summaries return `checks_flagged`. Fixed: duplicate `slip.footer` key in `v2.*.json` (the old text was winning), `seed_sample_brands` import of a function that did not exist. Wording still awaits pharmacist sign-off.
- Lead update (duplicate therapy, counter mode, Remote Guardian): rule spec and wording for the three duplicate kinds
  with a verified / "possible duplicate" policy, pharmacist-sourced test-set template + shape check, Phase 2 class-overlap
  template (empty), counter workflow / user-test / pilot docs, family alert policy + e-mail + consent wording, ADR-001
  (unresolved brand aggregate, proposed). Code: Resolver trace summary now reports `duplicate_groups=N` (count only,
  behaviour unchanged), `manage.py seed_demo`, counter-vs-analysis consistency test, consent / slip footer / Trust Center
  wording. Wording stays `PENDING` sign-off until a named pharmacist / clinician signs.
- Duplicate therapy: `duplicate_therapy` on `GET /api/analysis/{id}/` (read-time from the run snapshot), `duplicate_hint` on
  medication add, fixed-template family notices + one fixed Bangla line on the patient card.
- Counter check: `POST /api/counter/check/` (pharmacist / doctor / admin), numbers-only `CounterCheck` (new app
  `apps.counter`), admin-only `GET /api/counter/summary/`.
- Family alerts: events `family_attention` / `family_notice`, opt-in `FamilyLink.notify_enabled`, PHI-minimal e-mail
  task with a per-recipient daily cap, `GET /api/family/patients/{id}/timeline/`, `User.timezone` (profile PATCH).
- Day 10 (Lead): What-if / Digital Twin (`apps/twin`): `POST /api/twin/` adds one hypothetical drug to a completed run and
  compares the interaction picture (before / after, added findings with evidence, no-record pairs, limitations). Computed
  from the `Interaction` table only (no LLM), so it answers synchronously and always matches the Verifier's data. Same
  request = same scenario (no duplicates); `GET /api/twin/{id}/`, `GET /api/analysis/{id}/twin/` (history). Owner-only,
  audited (`twin_run`, `twin_read`), `no-store`, throttled (`twin`, `twin_read`). Labs/vitals do not change severity.
- Day 7: Verifier agent (`ai/agents/verifier.py`): re-checks every finding through `check_interaction` + the cited
  records, labels `verified / unverified / conflict`, downgrades uncited severities, reports missing/duplicate pairs,
  enforces the summary guardrail (dosing, "safe" claims, disclaimers). Guardrails: `claims_safety`, disclaimer checks.
  PII redaction: names, addresses, DOB, labelled IDs, Bangla digits, stable on re-run. LLM router: cloud calls are
  redacted at the door, sensitive text is local-only, optional fallback to Ollama. Manual tools:
  `manage.py verify_demo`, `manage.py run_pipeline`.
- Day 6: LangGraph pipeline (Resolver, Clinical Notes, Drug Interaction, Advisory), `AgentTrace`/`RiskFinding`
  persistence in `apps/analysis/runner.py`, live progress for the pipeline stepper.
- Day 4: `apps/drugs/services.py` (resolve_brand, lookup_drug, check_interaction, search), `/api/medications/resolve/`,
  `/api/drugs/search/`, DB-backed MCP server + SSE test client, `load_brands.py` + sample brand sheet, tests.
- Repo scaffold: backend (Django/DRF), frontend (React/Vite), MCP server skeleton, docs, vitals (roadmap) module.
- Home page header redesigned as a floating capsule (links in a segmented track, the section you are reading is highlighted as you scroll, language toggle, dark log-in button). Below 1100px the links move into a menu opened by a button (aria-expanded, closes on Escape, on choosing a link, or when the window widens). Link order now follows the page order. Frontend only: `pages/Landing.tsx`, `styles/landing.css`, `i18n/landing.{bn,en}.json`.
- Home page header: added a "Home" link (bn/en) that scrolls back to the top of the page.
- Landing: scroll-spy active-section line now scales with viewport height; header docks to a full-width bar on scroll; lighter outline Log in button.
- Landing: added thin page-scroll progress line on the docked header.