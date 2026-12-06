"""Public, read-only evaluation summary (GET /api/eval/summary/, roadmap #1).

Built from the same recorded runs as the admin dashboard (`dashboard._run_block` is an explicit allow-list of fields,
so nothing new can leak), minus everything per-case. It reads recorded runs and saved findings only and never computes
a number that a run did not measure.
"""
from django.utils import timezone

from . import dashboard, services

# Per-case rows: the dev split carries a pass/fail table in the admin dashboard; it is never public.
_PER_CASE_KEYS = ("cases",)


def _public_block(run, split: str):
    block = dashboard._run_block(run, split)
    if block is None:
        return None
    block = {key: value for key, value in block.items() if key not in _PER_CASE_KEYS}
    block["cases_hidden"] = True
    return block


def build_public_summary() -> dict:
    return {
        "generated_at": timezone.now(),
        "pairs": {split: _public_block(dashboard._latest_completed(split), split) for split in services.SPLITS},
        "set": services.describe_set(),
        "guardrail_audit": dashboard.guardrail_audit(),
    }
