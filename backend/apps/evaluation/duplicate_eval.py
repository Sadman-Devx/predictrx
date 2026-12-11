"""Scoring for the duplicate-medicine test set (docs/duplicate-test-set-guide.md). Pure: no database, no clock.

The resolver and the certainty check are passed in, so this module can be tested with plain functions and the command
(`run_duplicate_eval`) hands in the real ones. It measures what the code does against a pharmacist's ground truth:

  * recall on lists that really contain a repeat (found / expected), and whether the KIND was right;
  * false-alarm rate on lists with no repeat (look-alike names are reported on their own);
  * how many lists had an entry the system could not link to a generic (a gap is reported, never hidden);
  * `known_limit` rows (repeats the system is documented not to catch) on their own, never mixed into recall.
"""
from collections import Counter

from apps.drugs.duplicates import group_duplicates
from apps.evaluation import metrics

POSITIVE = ("multi_brand_same_generic", "same_entry_twice", "same_generic_different_strength")
NEGATIVE = ("lookalike_different_generic", "no_duplicate", "unresolved_or_fuzzy_entry")
OTHER = ("known_limit",)
SCENARIOS = POSITIVE + NEGATIVE + OTHER
KINDS = ("same_entry", "different_brand", "different_strength")


def parse_entries(text: str) -> list[tuple[str, str]]:
    """'Name A@500 mg | Name B' -> [('Name A', '500 mg'), ('Name B', '')]."""
    out = []
    for part in (text or "").split("|"):
        part = part.strip()
        if not part:
            continue
        name, _, strength = part.partition("@")
        out.append((name.strip(), strength.strip()))
    return out


def parse_expected(generics: str, kinds: str) -> list[tuple[str, set]]:
    """[(generic as written, {kinds})] in the order written. Kinds default to an empty set when not given."""
    wanted = [g.strip() for g in (generics or "").split("|") if g.strip()]
    by_name = {}
    for entry in (kinds or "").split("|"):
        generic, _, kind_part = entry.strip().partition(":")
        by_name[generic.strip().lower()] = {k.strip() for k in kind_part.split("+") if k.strip()}
    return [(g, by_name.get(g.lower(), set())) for g in wanted]


def score_case(row: dict, resolve, certainty_of) -> dict:
    """One list. `resolve(name, strength) -> resolve_brand-style dict`; `certainty_of(entry) -> confirmed | possible`."""
    scenario = row.get("scenario_type", "")
    entries, unlinked = [], 0
    for index, (name, strength) in enumerate(parse_entries(row.get("medications", "")), start=1):
        result = resolve(name, strength or None) or {}
        # A spelling match is a hint, never a link (rule.md): it does not join a group here either.
        linked = result.get("status") == "resolved" and result.get("match_type") != "fuzzy" and result.get("drug_id")
        if not linked:
            unlinked += 1
            continue
        entries.append({"medication_id": index, "drug_id": result["drug_id"], "generic_name": result.get("generic"),
                        "name": name, "strength": strength})
    groups = group_duplicates(entries, certainty_of=certainty_of)
    predicted = {g["drug_id"]: g for g in groups}

    expected, unresolvable = {}, []
    for generic, kinds in parse_expected(row.get("expected_duplicate_generics", ""), row.get("expected_kinds", "")):
        found = resolve(generic, None) or {}
        if found.get("status") == "resolved" and found.get("drug_id"):
            expected[found["drug_id"]] = kinds
        else:
            unresolvable.append(generic)

    outcome = {"case_id": row.get("case_id", ""), "scenario_type": scenario, "split": row.get("split", ""),
               "n_entries": len(entries) + unlinked, "n_unlinked": unlinked,
               "predicted_groups": [{"generic": g["generic_name"], "kinds": g["kinds"], "certainty": g["certainty"]}
                                    for g in groups],
               "data_problem": "", "detected": None, "kinds_ok": None, "extra_groups": None, "false_alarm": None}
    if unresolvable:
        outcome["data_problem"] = "expected generic not in the drug table: " + ", ".join(unresolvable)
    if scenario in POSITIVE or scenario in OTHER:
        if outcome["data_problem"]:
            return outcome
        outcome["detected"] = bool(expected) and all(drug_id in predicted for drug_id in expected)
        outcome["extra_groups"] = len(set(predicted) - set(expected))
        if outcome["detected"] and scenario in POSITIVE:
            outcome["kinds_ok"] = all(set(predicted[d]["kinds"]) == kinds for d, kinds in expected.items() if kinds)
    elif scenario in NEGATIVE:
        outcome["false_alarm"] = bool(predicted)
    return outcome


def summarise(outcomes: list[dict]) -> dict:
    pos = [o for o in outcomes if o["scenario_type"] in POSITIVE and not o["data_problem"]]
    neg = [o for o in outcomes if o["scenario_type"] in NEGATIVE]
    other = [o for o in outcomes if o["scenario_type"] in OTHER and not o["data_problem"]]
    detected = [o for o in pos if o["detected"]]

    def per_type(types, key, pool):
        return {t: metrics.rate(sum(1 for o in pool if o["scenario_type"] == t and o[key]),
                                sum(1 for o in pool if o["scenario_type"] == t)) for t in types}

    certainty = Counter(g["certainty"] for o in detected for g in o["predicted_groups"])
    return {
        "n_cases": len(outcomes),
        "recall": metrics.rate(len(detected), len(pos)),
        "recall_by_scenario": per_type(POSITIVE, "detected", pos),
        "kinds_correct_among_detected": metrics.rate(sum(1 for o in detected if o["kinds_ok"]), len(detected)),
        "positives_with_extra_group": metrics.rate(sum(1 for o in pos if o["extra_groups"]), len(pos)),
        "false_alarm": metrics.rate(sum(1 for o in neg if o["false_alarm"]), len(neg)),
        "false_alarm_by_scenario": per_type(NEGATIVE, "false_alarm", neg),
        "lists_with_unlinked_entry": metrics.rate(sum(1 for o in outcomes if o["n_unlinked"]), len(outcomes)),
        "entries_unlinked": metrics.rate(sum(o["n_unlinked"] for o in outcomes), sum(o["n_entries"] for o in outcomes)),
        "found_groups_by_certainty": {"confirmed": certainty.get("confirmed", 0), "possible": certainty.get("possible", 0)},
        "known_limit": metrics.rate(sum(1 for o in other if o["detected"]), len(other)),
        "data_problems": [{"case_id": o["case_id"], "problem": o["data_problem"]} for o in outcomes if o["data_problem"]],
    }


def format_report(summary: dict) -> list[str]:
    fr = metrics.format_rate
    lines = [f"Lists scored: {summary['n_cases']}",
             f"Recall (a repeat that is there is found): {fr(summary['recall'])}"]
    lines += [f"    {t}: {fr(r)}" for t, r in summary["recall_by_scenario"].items()]
    lines += [f"Right KIND among the repeats found: {fr(summary['kinds_correct_among_detected'])}",
              f"Repeats found WITH an extra group that is not expected: {fr(summary['positives_with_extra_group'])}",
              f"False alarm on lists with no repeat: {fr(summary['false_alarm'])}"]
    lines += [f"    {t}: {fr(r)}" for t, r in summary["false_alarm_by_scenario"].items()]
    c = summary["found_groups_by_certainty"]
    lines += [f"Lists with an entry that could not be linked to a generic: {fr(summary['lists_with_unlinked_entry'])}",
              f"Entries not linked: {fr(summary['entries_unlinked'])}",
              f"Groups found, by certainty: confirmed={c['confirmed']} possible={c['possible']}",
              f"Known limits (reported on their own, not in recall): {fr(summary['known_limit'])}"]
    return lines
