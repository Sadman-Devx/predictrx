"""Grade how well the vision step READS photos (roadmap #1 / #8). Prints n, recall, precision and name error, with 95% intervals,
overall and per legibility label.

    python manage.py run_scan_eval --path data/fixtures/eval_scans.csv --images-dir data/eval/scan_images
    python manage.py run_scan_eval --path ... --images-dir ... --split dev --cases
    python manage.py run_scan_eval --path ... --images-dir ... --split test --confirm-test --json data/processed/scan_eval_test.json

CSV columns (header row required):
    image_file          file name inside --images-dir (JPEG / PNG / WebP; no patient name, phone or ID visible)
    expected_medicines  what the reviewer reads on the image, "|" separated (brand or generic, as printed)
    legibility          clear | partial | poor      (the reviewer's judgement of the PHOTO, decided before running anything)
    split               dev | test
and optionally  mode (prescription | strip, default prescription), reviewed_by, source_ref.

Rules (same spirit as run_eval, docs/rule.md):
  * Real model calls: every row costs one vision call. The token / cost summary is printed (prices come from LLM_PRICING_JSON).
  * Default split is dev. The test split needs --confirm-test, and it refuses to overwrite an existing --json report: the
    test split is reported ONCE. Do not change prompts or data after seeing it.
  * Test runs print and store counts only: no per-case list, so there is nothing to "fix until it passes".
  * Rows without `reviewed_by` are refused for the test split and counted as a caveat for dev. A missing reviewer is never invented.
  * A provider outage (HTTP 429/5xx, timeout) is retried, and if it still fails that image is EXCLUDED from the metrics and listed
    separately: a Google 503 is not a reading error. The test split refuses to report while any image is excluded (re-run it).
  * Nothing is written to the database (no EvalRun row, no migration). The image never leaves the machine except through the
    configured vision model, exactly as in a real scan; use SCAN_VISION_LOCAL=true to keep it local.
"""
import csv
import json
import logging
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from ai.extraction import prescription
from ai.llm.router import LLMNotConfigured
from ai.llm.usage import usage_scope
from apps.clinical.services import sniff_image_type
from apps.evaluation import metrics
from apps.evaluation.retry import ProviderUnavailable, call_with_retry

logger = logging.getLogger(__name__)

REQUIRED = ("image_file", "expected_medicines", "legibility", "split")
MIN_CASES_WARN = 30


def _read_rows(path: Path) -> list:
    try:
        handle = path.open(newline="", encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise CommandError(f"Input not found: {path}") from exc
    with handle:
        reader = csv.DictReader(handle)
        headers = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED if c not in headers]
        if missing:
            raise CommandError(f"Missing column(s): {', '.join(missing)}. Found: {', '.join(h for h in headers if h) or 'none'}")
        reader.fieldnames = headers
        rows = []
        for line_no, row in enumerate(reader, start=2):
            clean = {k: (v or "").strip() for k, v in row.items() if k and isinstance(v, (str, type(None)))}
            if any(clean.values()):
                rows.append((line_no, clean))
        return rows


class Command(BaseCommand):
    help = "Grade the prescription / strip reading step on labelled images (recall, precision, name error by legibility)."

    def add_arguments(self, parser):
        parser.add_argument("--path", type=Path, required=True, help="CSV of labelled images (see the module docstring).")
        parser.add_argument("--images-dir", type=Path, required=True)
        parser.add_argument("--split", choices=["dev", "test"], default="dev")
        parser.add_argument("--confirm-test", action="store_true", help="Required for --split test (it is reported once).")
        parser.add_argument("--cases", action="store_true", help="Dev split only: print each image with its outcome.")
        parser.add_argument("--json", type=Path, dest="json_path", help="Also write the report to this file.")

    def handle(self, *args, **opts):
        split, json_path = opts["split"], opts["json_path"]
        if split == "test":
            if not opts["confirm_test"]:
                raise CommandError("The test split is reported once. Re-run with --confirm-test when the data and prompts are frozen.")
            if json_path is not None and json_path.exists():
                raise CommandError(f"{json_path} already exists: the test split was already reported. Do not tune and re-run.")
        if opts["cases"] and split == "test":
            raise CommandError("--cases is dev only: a per-image list of the test split invites tuning on it.")

        rows = [(n, r) for n, r in _read_rows(opts["path"]) if r["split"].lower() == split]
        if not rows:
            raise CommandError(f"No rows for split '{split}' in {opts['path']}.")
        unreviewed = sum(1 for _, r in rows if not r.get("reviewed_by"))
        if split == "test" and unreviewed:
            raise CommandError(f"{unreviewed} test row(s) have no reviewed_by. Ground truth needs a real reviewer before the test run.")

        cases, per_case, keys, excluded = [], [], [], []
        with usage_scope() as usage:
            for line_no, row in rows:
                expected = [x.strip() for x in row["expected_medicines"].split("|") if x.strip()]
                if not expected:
                    raise CommandError(f"line {line_no}: expected_medicines is empty.")
                mode = row.get("mode") or prescription.DEFAULT_MODE
                try:
                    mode = prescription.normalize_mode(mode)
                except ValueError as exc:
                    raise CommandError(f"line {line_no}: {exc}") from exc
                image_path = opts["images_dir"] / row["image_file"]
                try:
                    data = image_path.read_bytes()
                except OSError as exc:
                    raise CommandError(f"line {line_no}: cannot read image '{row['image_file']}'.") from exc
                media_type = sniff_image_type(data[:16])
                if media_type is None:
                    raise CommandError(f"line {line_no}: '{row['image_file']}' is not a JPEG, PNG or WebP image.")

                predicted, failure = None, ""
                self.stdout.write(f"  [{line_no}] {row['image_file']} ({mode}) ...")
                try:
                    result = call_with_retry(
                        lambda: prescription.extract_from_image(data, media_type, mode),
                        on_retry=lambda why, wait: self.stdout.write(f"      provider error ({why}); retrying in {wait:.0f}s"),
                    )
                    predicted = [d["brand_name"] or d["raw_text"] for d in result.drafts]
                except ProviderUnavailable as exc:
                    excluded.append({"image_file": row["image_file"], "reason": exc.reason})
                    self.stdout.write(self.style.WARNING(f"      provider unavailable ({exc.reason}): image excluded from the metrics"))
                    continue
                except LLMNotConfigured as exc:
                    raise CommandError("No vision model is configured (see .env: SCAN_VISION_LOCAL / GEMINI_* / CLOUD_LLM_MODEL).") from exc
                except prescription.ExtractionError as exc:
                    failure = exc.code
                except Exception as exc:  # noqa: BLE001 — one bad image must not hide the other results
                    logger.error("scan eval line %s failed (%s)", line_no, exc.__class__.__name__)
                    failure = "extraction_failed"

                case = {"expected": expected, "predicted": predicted, "legibility": row["legibility"], "failure": failure}
                cases.append(case)
                keys.append((row["image_file"], "|".join(sorted(expected)), row["legibility"].lower(), split, mode))
                if split == "dev":
                    per_case.append({"image_file": row["image_file"], "mode": mode, "legibility": row["legibility"].lower(),
                                     "expected": expected, "predicted": predicted, "failure": failure})

        if split == "test" and excluded:
            raise CommandError(f"{len(excluded)} test image(s) hit a provider outage ({', '.join(e['image_file'] for e in excluded)}). "
                               "No report written: the test split must be complete. Re-run when the service is back.")
        if not cases:
            raise CommandError("Every image hit a provider outage: nothing to measure. Check the model name, key and network, then re-run.")
        report = metrics.scan_metrics(cases)
        caveats = []
        if excluded:
            caveats.append(f"{len(excluded)} image(s) excluded after provider outages: "
                           f"{', '.join(e['image_file'] for e in excluded)}. The numbers cover the rest only; re-run to include them.")
        if len(cases) < MIN_CASES_WARN:
            caveats.append(f"Only {len(cases)} images: read the confidence intervals, not the bare percentages.")
        for name, block in report["by_legibility"].items():
            if block["n_cases"] < 10:
                caveats.append(f"Only {block['n_cases']} '{name}' image(s): this slice says very little.")
        if unreviewed:
            caveats.append(f"{unreviewed} row(s) have no reviewer (dev work only).")
        if not report["by_legibility"].get("poor"):
            caveats.append("No 'poor' images: reading under bad conditions is not measured.")

        providers = sorted({f"{c['provider']}:{c['model']}" for c in usage.calls if c["model"]})
        payload = {
            "generated_at": timezone.now().isoformat(timespec="seconds"),
            "split": split,
            "fingerprint": metrics.fingerprint(keys),
            "metrics": report,
            "models_used": providers,
            "usage": usage.summary(),
            "caveats": caveats,
            "excluded_provider_errors": excluded,
        }
        if split == "dev":
            payload["cases"] = per_case

        out = self.stdout
        out.write(f"scan eval, split={split}, {len(cases)} images (real model calls)")
        for line in metrics.format_scan_report(report):
            out.write(line)
        if report["failures_by_code"]:
            out.write(f"scan failures by code: {report['failures_by_code']}")
        if payload["usage"]:
            u = payload["usage"]
            cost = "unknown (set LLM_PRICING_JSON)" if u["cost_usd"] is None else f"${u['cost_usd']:.4f}"
            out.write(f"model calls: {u['calls']}, tokens in/out: {u['input_tokens']}/{u['output_tokens']}, cost: {cost}")
        for note in caveats:
            out.write(self.style.WARNING(f"  caveat: {note}"))
        if opts["cases"]:
            for item in per_case:
                shown = "FAILED " + item["failure"] if item["predicted"] is None else ", ".join(item["predicted"]) or "(empty)"
                out.write(f"  {item['image_file']} [{item['legibility']}/{item['mode']}] expected: {', '.join(item['expected'])} | got: {shown}")
        if json_path is not None:
            json_path.parent.mkdir(parents=True, exist_ok=True)
            json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            out.write(f"report written to {json_path}")