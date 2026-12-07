"""Duplicate-medicine grouping, shared by the analysis result, medication entry and the counter check.

One rule, three callers (so they can never disagree about what a duplicate is):

  * A duplicate is the SAME generic drug (same `drug_id`) entered two or more times.
  * Only entries that are really linked to a drug count. An entry without a drug (unresolved, a typo-level "did you
    mean" hint, a gap) never forms a duplicate: a guess must not become a claim (docs/rule.md §1). Gaps stay in their
    own list (`gaps` of an analysis result, `not_checked` of a counter check).
  * One entry is one entry: the same medication id seen twice is counted once.
  * Pure function: no database, no clock. It runs on a frozen run snapshot, on live rows and on a counter request.
"""
from collections.abc import Iterable


def _clean(text) -> str:
    return " ".join(str(text or "").split())


def _int_or_none(value) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def group_duplicates(entries: Iterable[dict]) -> list[dict]:
    """Groups of 2+ entries that share a drug, ordered by drug id.

    Each entry: {"drug_id", "generic_name", "name", "medication_id"} (`medication_id` may be missing / None).
    Each group: {"drug_id", "generic_name", "count", "medication_ids", "entered_names"}.
    """
    groups: dict[int, dict] = {}
    seen_medications: set[int] = set()
    for entry in entries:
        drug_id = _int_or_none(entry.get("drug_id"))
        if not drug_id:
            continue  # no drug link -> never a duplicate
        medication_id = _int_or_none(entry.get("medication_id"))
        if medication_id is not None:
            if medication_id in seen_medications:
                continue  # the same entry twice is still one entry
            seen_medications.add(medication_id)

        group = groups.setdefault(
            drug_id,
            {"drug_id": drug_id, "generic_name": None, "count": 0, "medication_ids": [], "entered_names": []},
        )
        group["count"] += 1
        if medication_id is not None:
            group["medication_ids"].append(medication_id)
        generic = _clean(entry.get("generic_name"))
        if generic and not group["generic_name"]:
            group["generic_name"] = generic
        name = _clean(entry.get("name"))
        if name and name not in group["entered_names"]:
            group["entered_names"].append(name)

    found = [g for g in groups.values() if g["count"] >= 2]
    for group in found:
        group["medication_ids"].sort()
    return sorted(found, key=lambda g: g["drug_id"])
