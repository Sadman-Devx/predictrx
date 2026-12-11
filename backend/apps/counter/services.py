"""Pharmacy-counter check: a quick interaction look-up for medicines typed at the counter (no patient, no LLM).

Rules (docs/rule.md):
  * The server groups by `drug_id` and reads pairs from the `Interaction` table only. Evidence is built by the SAME
    functions as an analysis result (`results.evidence_index` / `evidence_items` / `build_excerpt`), so the excerpt
    guardrail (no dosing language, no "safe" claim) is identical and the two screens cannot disagree.
  * "No record" is never "safe": a pair without a record is listed as `no_record` with the standard note.
  * An item without a usable drug is `not_checked` (shown, never hidden, never guessed).
  * Nothing typed is stored. Only a `CounterCheck` row of numbers is saved, and the audit entry holds the count only.
"""
import time
from itertools import combinations
from types import SimpleNamespace

from django.conf import settings
from rest_framework import status
from rest_framework.exceptions import APIException

from ai.guardrails.output_checks import DISCLAIMER_BN, DISCLAIMER_EN
from apps.analysis import results
from apps.audit import services as audit
from apps.drugs.duplicates import group_duplicates
from apps.drugs.models import Drug, Interaction
from apps.drugs.services import NO_RECORD_NOTE, SEVERITY_RANK, duplicate_certainty

from .models import CounterCheck


class CounterRequestError(APIException):
    """Client-fixable problem. Shape: {"error": {"code": <specific>, "message": ..., "details": {...}}}."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "bad_request"

    def __init__(self, code: str, message: str, *, http_status: int | None = None, **extra):
        super().__init__(detail={"detail": message, "code": code, **extra})
        if http_status:
            self.status_code = http_status


def max_items() -> int:
    return settings.COUNTER_CHECK_MAX_ITEMS


def _drug_ref(drug: Drug) -> dict:
    return {"id": drug.id, "generic_name": drug.generic_name}


def compute_check(items: list[dict]) -> dict:
    """The answer for one request (database reads only). `items`: [{drug_id|None, typed, strength}]."""
    drug_ids = sorted({i["drug_id"] for i in items if i.get("drug_id")})
    drugs = {d.id: d for d in Drug.objects.filter(pk__in=drug_ids)}

    entries: list[dict] = []
    not_checked: list[dict] = []
    typed_by_drug: dict[int, list[str]] = {}
    for index, item in enumerate(items):
        typed = (item.get("typed") or "").strip()
        drug = drugs.get(item.get("drug_id")) if item.get("drug_id") else None
        if drug is None:
            not_checked.append({
                "index": index, "typed": typed, "strength": (item.get("strength") or "").strip(),
                "reason": "unknown_drug" if item.get("drug_id") else "no_drug_selected",
            })
            continue
        entries.append({"drug_id": drug.id, "generic_name": drug.generic_name, "name": typed or drug.generic_name,
                        "strength": (item.get("strength") or "").strip()})
        names = typed_by_drug.setdefault(drug.id, [])
        if typed and typed not in names:
            names.append(typed)

    duplicates = [
        {k: v for k, v in g.items() if k != "medication_ids"}
        for g in group_duplicates(entries, certainty_of=duplicate_certainty)
    ]

    known = sorted({e["drug_id"] for e in entries})
    combos = list(combinations(known, 2))
    by_pair: dict[tuple[int, int], list[tuple]] = {}
    if combos:
        rows = Interaction.objects.filter(drug_a_id__in=known, drug_b_id__in=known).values_list(
            "id", "drug_a_id", "drug_b_id", "severity", "source")
        for row in rows:
            by_pair.setdefault((row[1], row[2]), []).append(row)

    shims, meta = [], []
    no_record = []
    for a_id, b_id in combos:
        rows = by_pair.get((a_id, b_id))
        if not rows:
            no_record.append({"drug_a": _drug_ref(drugs[a_id]), "drug_b": _drug_ref(drugs[b_id]),
                              "status": "no_record", "note": NO_RECORD_NOTE})
            continue
        rows = sorted(rows, key=lambda r: (-SEVERITY_RANK.get(r[3], 0), r[4], r[0]))
        severity = rows[0][3] if rows[0][3] in SEVERITY_RANK else "unknown"
        known_severities = {r[3] for r in rows if r[3] != "unknown"}
        shims.append(SimpleNamespace(
            evidence=[{"type": "interaction", "id": r[0], "source": r[4]} for r in rows],
            drug_a=drugs[a_id], drug_b=drugs[b_id], confidence=None,
        ))
        meta.append((a_id, b_id, severity, len(known_severities) > 1))

    index = results.evidence_index(shims)  # one query for every pair
    pairs = []
    for shim, (a_id, b_id, severity, conflict) in zip(shims, meta):
        pairs.append({
            "drug_a": _drug_ref(drugs[a_id]), "drug_b": _drug_ref(drugs[b_id]),
            "entered_names_a": typed_by_drug.get(a_id, []), "entered_names_b": typed_by_drug.get(b_id, []),
            "severity": severity, "severity_conflict": conflict,
            "evidence": results.evidence_items(shim, index),
        })
    pairs.sort(key=lambda p: (-SEVERITY_RANK.get(p["severity"], 0), p["drug_a"]["id"], p["drug_b"]["id"]))

    max_severity = max((p["severity"] for p in pairs), key=lambda s: SEVERITY_RANK.get(s, 0)) if pairs else None
    return {
        "n_meds": len(items),
        "n_pairs": len(pairs),
        "n_pairs_checked": len(combos),
        "max_severity": max_severity,
        "pairs": pairs,
        "no_record": no_record,
        "duplicates": duplicates,
        "not_checked": not_checked,
        "no_record_note": NO_RECORD_NOTE,
        "disclaimer_version": settings.DISCLAIMER_VERSION,
        "disclaimer": {"version": settings.DISCLAIMER_VERSION, "text_en": DISCLAIMER_EN, "text_bn": DISCLAIMER_BN},
    }


def run_counter_check(request, items: list[dict]) -> dict:
    """Compute, save the numbers-only row and write the audit entry. Call inside `transaction.atomic()`."""
    started = time.perf_counter()
    body = compute_check(items)
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    CounterCheck.objects.create(
        user=request.user, n_meds=body["n_meds"], n_pairs=body["n_pairs"], max_severity=body["max_severity"] or "",
        duplicate=bool(body["duplicates"]), ms=elapsed_ms,
    )
    audit.record(request, audit.COUNTER_CHECK, count=len(items))  # count only: no names, no ids
    return body
