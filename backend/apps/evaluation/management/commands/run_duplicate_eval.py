"""Score the duplicate-medicine detection against the pharmacist-sourced test set (docs/duplicate-test-set-guide.md).

    python manage.py run_duplicate_eval --path data/fixtures/duplicate_cases.csv
    python manage.py run_duplicate_eval --path ... --split dev --cases
    python manage.py run_duplicate_eval --path ... --split test --confirm-test --json data/processed/duplicate_eval_test.json

CSV columns (header = data/fixtures/duplicate_cases_template.csv):
    case_id, scenario_type, medications, expected_duplicate_generics, expected_kinds,
    source_ref, reviewed_by, reviewed_on, split, notes

What it does: every medicine of a list goes through the SAME `resolve_brand` the app uses, then `group_duplicates` with the
same certainty check. A spelling (fuzzy) match is not a link. It reads the brand table of the database it runs against, so
the numbers describe THAT data: load the brand mapping first, and say which one when you report.

Rules (same spirit as run_eval / run_scan_eval, docs/rule.md):
  * No model call, no network, nothing written to the database.
  * A row without case_id, reviewed_by, source_ref or reviewed_on is refused: ground truth needs a real reviewer.
  * Default split is dev. The test split needs --confirm-test, prints counts only (no per-list outcome), and refuses to
    overwrite an existing --json report: the test split is reported ONCE. Do not change data or code after seeing it.
  * An expected generic that is not in the drug table is a DATA problem: that list is left out of recall and listed.
  * n is printed next to every number. With 30 to 40 lists the intervals are wide.
"""
import csv
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.drugs import services as drug_services
from apps.evaluation import duplicate_eval, metrics

COLUMNS = ("case_id", "scenario_type", "medications", "expected_duplicate_generics", "expected_kinds",
           "source_ref", "reviewed_by", "reviewed_on", "split", "notes")
REQUIRED_VALUES = ("case_id", "scenario_type", "medications", "source_ref", "reviewed_by", "reviewed_on", "split")
MIN_CASES_WARN = 30


def _read_rows(path: Path) -> list[tuple[int, dict]]:
    try:
        handle = path.open(newline="", encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise CommandError(f"Input not found: {path}") from exc
    with handle:
        reader = csv.DictReader(handle)
        headers = [(h or "").strip().lower() for h in (reader.fieldnames or [])]
        if headers != list(COLUMNS):
            raise CommandError(f"The header must be exactly: {','.join(COLUMNS)}. Found: {','.join(headers) or 'none'}")
        reader.fieldnames = headers
        rows = []
        for line_no, row in enumerate(reader, start=2):
            clean = {k: (v or "").strip() for k, v in row.items() if k}
            if any(clean.values()):
                rows.append((line_no, clean))
    return rows


class Command(BaseCommand):
    help = "Score duplicate-medicine detection on the pharmacist-sourced set (recall, false alarm, kind, unlinked)."

    def add_arguments(self, parser):
        parser.add_argument("--path", type=Path, required=True)
        parser.add_argument("--split", choices=["dev", "test"], default="dev")
        parser.add_argument("--confirm-test", action="store_true", help="Required for --split test (it is reported once).")
        parser.add_argument("--cases", action="store_true", help="Dev split only: print each list with its outcome.")
        parser.add_argument("--json", type=Path, dest="json_path", help="Also write the report to this file.")

    def handle(self, *args, **opts):
        split, json_path = opts["split"], opts["json_path"]
        if split == "test":
            if not opts["confirm_test"]:
                raise CommandError("The test split is reported once. Re-run with --confirm-test when data and code are frozen.")
            if json_path is not None and json_path.exists():
                raise CommandError(f"{json_path} already exists: the test split was already reported. Do not tune and re-run.")
        if opts["cases"] and split == "test":
            raise CommandError("--cases is dev only: a per-list outcome of the test split invites tuning on it.")

        all_rows = _read_rows(opts["path"])
        problems, seen = [], set()
        for line_no, row in all_rows:
            missing = [c for c in REQUIRED_VALUES if not row.get(c)]
            if missing:
                problems.append(f"line {line_no}: {', '.join(missing)} missing")
            if row.get("scenario_type") and row["scenario_type"] not in duplicate_eval.SCENARIOS:
                problems.append(f"line {line_no}: unknown scenario_type '{row['scenario_type']}'")
            if row.get("split") and row["split"].lower() not in ("dev", "test"):
                problems.append(f"line {line_no}: split must be dev or test")
            if row.get("case_id") in seen:
                problems.append(f"line {line_no}: case_id '{row['case_id']}' is used twice")
            seen.add(row.get("case_id"))
        if problems:
            raise CommandError("Refused: " + "; ".join(problems[:10]) + (" ..." if len(problems) > 10 else ""))

        rows = [(n, r) for n, r in all_rows if r["split"].lower() == split]
        if not rows:
            raise CommandError(f"No rows for split '{split}' in {opts['path']}.")

        outcomes = [duplicate_eval.score_case(r, drug_services.resolve_brand, drug_services.duplicate_certainty)
                    for _, r in rows]
        summary = duplicate_eval.summarise(outcomes)

        self.stdout.write(f"Duplicate-medicine eval, split={split}, n={len(rows)} lists")
        if len(rows) < MIN_CASES_WARN:
            self.stdout.write(self.style.WARNING(f"Only {len(rows)} lists (the plan is {MIN_CASES_WARN} to 40): the intervals are wide."))
        for line in duplicate_eval.format_report(summary):
            self.stdout.write("  " + line)
        for item in summary["data_problems"]:
            self.stdout.write(self.style.WARNING(f"  data problem, left out of recall: {item['case_id']}: {item['problem']}"))
        if split == "dev" and opts["cases"]:
            self.stdout.write("Per list (dev only):")
            for o in outcomes:
                self.stdout.write(f"  {o['case_id']} [{o['scenario_type']}] detected={o['detected']} false_alarm={o['false_alarm']} "
                                  f"kinds_ok={o['kinds_ok']} unlinked={o['n_unlinked']} groups={o['predicted_groups']}")

        if json_path is not None:
            fingerprint = metrics.fingerprint([(r["case_id"], r["scenario_type"], r["medications"],
                                                r["expected_duplicate_generics"], r["expected_kinds"], r["split"])
                                               for _, r in rows])
            report = {"split": split, "n": len(rows), "created_at": timezone.now().isoformat(timespec="seconds"),
                      "case_fingerprint": fingerprint, "summary": summary}
            json_path.parent.mkdir(parents=True, exist_ok=True)
            json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            self.stdout.write(f"Report written to {json_path}")
