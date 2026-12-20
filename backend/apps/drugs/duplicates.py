"""Duplicate-medicine grouping, shared by the analysis result, medication entry and the counter check.

One rule, three callers (so they can never disagree about what a duplicate is):

  * A duplicate is the SAME generic drug (same `drug_id`) entered two or more times.
  * Only entries that are really linked to a drug count. An entry without a drug (unresolved, a typo-level "did you
    mean" hint, a gap) never forms a duplicate: a guess must not become a claim (docs/rule.md §1). Gaps stay in their
    own list (`gaps` of an analysis result, `not_checked` of a counter check).
  * One entry is one entry: the same medication id seen twice is counted once.
  * Pure function: no database, no clock. It runs on a frozen run snapshot, on live rows and on a counter request.

Each group also says WHAT kind of repeat it is and HOW SURE the link to the generic is
(docs/duplicate-therapy-rule-spec.md, sections 3 and 5):

  * `kinds`: a list, in this order, of `same_entry` (same name twice), `different_brand` (more than one name) and
    `different_strength` (both strengths written and they differ). It is the union over all pairs of the group.
  * `certainty`: `confirmed` only if EVERY entry reached the generic by a verified brand row or by its generic name;
    otherwise `possible` ("possible duplicate, check the pack"). The check itself is injected (`certainty_of`) so this
    module stays free of the database; with no check given the answer is `possible`, never `confirmed`.
"""
import re
from collections.abc import Callable, Iterable
from itertools import combinations

KIND_SAME_ENTRY = "same_entry"
KIND_DIFFERENT_BRAND = "different_brand"
KIND_DIFFERENT_STRENGTH = "different_strength"
KIND_ORDER = (KIND_SAME_ENTRY, KIND_DIFFERENT_BRAND, KIND_DIFFERENT_STRENGTH)

CERTAINTY_CONFIRMED = "confirmed"
CERTAINTY_POSSIBLE = "possible"


def _clean(text) -> str:
    return " ".join(str(text or "").split())


def _int_or_none(value) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _name_and_strength(entry: dict) -> tuple[str, tuple[float, str] | None]:
    """The entered name (normalised like the resolver does) and the strength.

    The strength is the `strength` field, or else the first number WITH a unit written inside the name ("napa 500 mg").
    A bare number inside a name is left in the name: "Vitamin B12" is not a strength."""
    from apps.drugs.services import _STRENGTH_RE, _key, _parse_strength, _strip_forms  # one normaliser, same as the resolver

    name = _strip_forms(_key(_clean(entry.get("name"))))
    strength = _parse_strength(_clean(entry.get("strength")) or None)
    for match in _STRENGTH_RE.finditer(name):
        if match.group(2):  # has a unit
            strength = strength or _parse_strength(match.group(0))
            name = re.sub(r"\s+", " ", name[: match.start()] + " " + name[match.end():]).strip()
            break
    return name, strength


def _strength_conflict(a: tuple[float, str] | None, b: tuple[float, str] | None) -> bool:
    """Both strengths were written and they differ. A missing strength is never a conflict."""
    if a is None or b is None:
        return False
    (a_value, a_unit), (b_value, b_unit) = a, b
    if a_unit and b_unit and a_unit != b_unit:
        return True
    return abs(a_value - b_value) >= 1e-9


def _kinds(members: list[dict]) -> list[str]:
    parsed = [_name_and_strength(m) for m in members]
    found: set[str] = set()
    for (name_a, strength_a), (name_b, strength_b) in combinations(parsed, 2):
        if _strength_conflict(strength_a, strength_b):
            found.add(KIND_DIFFERENT_STRENGTH)
        elif name_a and name_a == name_b:
            found.add(KIND_SAME_ENTRY)
        else:
            found.add(KIND_DIFFERENT_BRAND)
    return [kind for kind in KIND_ORDER if kind in found]


def _certainty(members: list[dict], certainty_of: Callable[[dict], str] | None) -> str:
    if certainty_of is None:
        return CERTAINTY_POSSIBLE
    return CERTAINTY_CONFIRMED if all(certainty_of(m) == CERTAINTY_CONFIRMED for m in members) else CERTAINTY_POSSIBLE


def group_duplicates(entries: Iterable[dict], certainty_of: Callable[[dict], str] | None = None) -> list[dict]:
    """Groups of 2+ entries that share a drug, ordered by drug id.

    Each entry: {"drug_id", "generic_name", "name", "medication_id"} (`medication_id` may be missing / None) and,
    optionally, "strength" (text as written; used only to tell the kinds apart).
    Each group: {"drug_id", "generic_name", "count", "medication_ids", "entered_names", "kinds", "certainty"}.
    `certainty_of(entry) -> "confirmed" | "possible"` is called only for entries of a real group.
    """
    groups: dict[int, dict] = {}
    members: dict[int, list[dict]] = {}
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
        members.setdefault(drug_id, []).append({
            "drug_id": drug_id, "medication_id": medication_id, "generic_name": _clean(entry.get("generic_name")),
            "name": _clean(entry.get("name")), "strength": _clean(entry.get("strength")),
        })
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
        group["kinds"] = _kinds(members[group["drug_id"]])
        group["certainty"] = _certainty(members[group["drug_id"]], certainty_of)
    return sorted(found, key=lambda g: g["drug_id"])
