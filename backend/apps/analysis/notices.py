"""Fixed-wording notices about a medicine that appears more than once in a list.

These texts are NOT written by a model: they are templates, so no new medical fact can appear (docs/rule.md §2). They
carry at most the GENERIC name of the medicine, never a strength, a frequency, a brand or any text the person typed.
Every rendered text is passed through the same output guardrail as every other text we show; a text that would fail it
falls back to the version without a name.

Two tiers (certainty of the link to the generic): the plain line when every entry is `confirmed`, and a "may appear"
line when any entry is only `possible`. Neither tier says which kind of repeat it is (same name, other brand, other
strength): that stays in the staff view.

Used by:
  * apps/patients/family.py        -> `notices` of the family summary
  * apps/analysis/patient_card.py  -> one fixed Bangla line on the patient card
"""
from ai.guardrails.output_checks import claims_safety, contains_dosing_language

# Patient card: no name at all, so the line is true for any list and can never leak a typed word.
DUPLICATE_CARD_LINE_BN = "একই ওষুধ তালিকায় একাধিকবার আছে। বিষয়টি নিয়ে চিকিৎসকের সঙ্গে কথা বলুন।"

# Same line when the link to the generic is only `possible` (an unverified brand row or a spelling match): "may".
DUPLICATE_CARD_POSSIBLE_LINE_BN = "একই ওষুধ তালিকায় একাধিকবার থাকতে পারে। বিষয়টি নিয়ে চিকিৎসকের সঙ্গে কথা বলুন।"

# Family summary: (Bangla, English). `{name}` is the generic name from the run's frozen snapshot.
_FAMILY_WITH_NAME = (
    "একই ওষুধ ({name}) তালিকায় একাধিকবার আছে। বিষয়টি নিয়ে চিকিৎসকের সঙ্গে কথা বলুন।",
    "The same medicine ({name}) appears more than once in the list. Please talk to the doctor about this.",
)
_FAMILY_WITHOUT_NAME = (
    DUPLICATE_CARD_LINE_BN,
    "The same medicine appears more than once in the list. Please talk to the doctor about this.",
)

_FAMILY_POSSIBLE_WITH_NAME = (
    "একই ওষুধ ({name}) তালিকায় একাধিকবার থাকতে পারে। বিষয়টি নিয়ে চিকিৎসকের সঙ্গে কথা বলুন।",
    "The same medicine ({name}) may appear more than once in the list. Please talk to the doctor about this.",
)
_FAMILY_POSSIBLE_WITHOUT_NAME = (
    DUPLICATE_CARD_POSSIBLE_LINE_BN,
    "The same medicine may appear more than once in the list. Please talk to the doctor about this.",
)

NOTICE_KIND_DUPLICATE = "duplicate_medicine"


def passes_guardrail(*texts: str) -> bool:
    """True when none of the texts has dosing / stop / start language or an un-negated \"safe\" claim."""
    return not any(contains_dosing_language(t) or claims_safety(t) for t in texts)


def card_line_for(groups: list[dict]) -> str:
    """The one patient-card line: plain only if EVERY group is `confirmed`; otherwise the "may appear" line."""
    return DUPLICATE_CARD_LINE_BN if groups and all(g.get("certainty") == "confirmed" for g in groups) \
        else DUPLICATE_CARD_POSSIBLE_LINE_BN


def family_duplicate_notices(groups: list[dict]) -> list[dict]:
    """One notice per duplicate group: [{kind, medicine, message_bn, message_en}]. `medicine` is a generic name or None.

    The wording follows the group's `certainty` (docs/duplicate-therapy-rule-spec.md section 5). A group without a
    `certainty` is treated as `possible`: never state a repeat as certain when nobody checked the link."""
    notices = []
    for group in groups:
        name = " ".join(str(group.get("generic_name") or "").split())
        confirmed = group.get("certainty") == "confirmed"
        without_name = _FAMILY_WITHOUT_NAME if confirmed else _FAMILY_POSSIBLE_WITHOUT_NAME
        with_name = _FAMILY_WITH_NAME if confirmed else _FAMILY_POSSIBLE_WITH_NAME
        message_bn, message_en = without_name
        shown = None
        if name:
            candidate_bn = with_name[0].format(name=name)
            candidate_en = with_name[1].format(name=name)
            if passes_guardrail(candidate_bn, candidate_en):
                message_bn, message_en, shown = candidate_bn, candidate_en, name
        notices.append(
            {"kind": NOTICE_KIND_DUPLICATE, "medicine": shown, "message_bn": message_bn, "message_en": message_en}
        )
    return notices
