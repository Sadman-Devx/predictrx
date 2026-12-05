"""Day 8: the prescription draft validator. Pure: no database, no model call (parse_model_output takes text)."""
import json

import pytest

from ai.extraction.prescription import MAX_DRAFTS, MAX_LEN, ExtractionError, parse_model_output


def reply(meds, **extra):
    return json.dumps({"is_prescription": True, "legibility": "clear", "medications": meds, **extra})


def test_plain_object_becomes_drafts():
    result = parse_model_output(reply([{"raw_text": "Tab. Napa 500mg", "brand_name": "Napa",
                                        "strength": "500 mg", "frequency": "1+0+1"}]))
    assert result.legibility == "clear"
    assert result.drafts == [{"raw_text": "Tab. Napa 500mg", "brand_name": "Napa", "strength": "500 mg",
                              "frequency": "1+0+1"}]


def test_fenced_json_is_accepted():
    text = "```json\n" + reply([{"raw_text": "Napa", "brand_name": "Napa"}]) + "\n```"
    assert len(parse_model_output(text).drafts) == 1


def test_chatter_around_the_object_is_ignored():
    text = 'Here you go: {"is_prescription": true, "medications": [{"brand_name": "Napa"}]} hope that helps'
    drafts = parse_model_output(text).drafts
    assert drafts[0]["raw_text"] == "Napa"  # raw_text falls back to the brand name


def test_bare_list_is_accepted():
    drafts = parse_model_output('[{"raw_text": "Napa 500", "brand_name": "Napa"}]').drafts
    assert drafts[0]["brand_name"] == "Napa"


def test_bangla_names_survive_untouched():
    drafts = parse_model_output(reply([{"raw_text": "ট্যাব. নাপা ৫০০", "brand_name": "নাপা"}])).drafts
    assert drafts[0]["brand_name"] == "নাপা"


@pytest.mark.parametrize("flag", [False, "false", "No"])
def test_not_a_prescription(flag):
    with pytest.raises(ExtractionError) as err:
        parse_model_output(json.dumps({"is_prescription": flag, "medications": []}))
    assert err.value.code == "not_a_prescription"


@pytest.mark.parametrize("text", ["I cannot read this image.", "{}", '{"medications": "Napa"}', "", "[1, 2"])
def test_garbage_is_invalid_model_output(text):
    with pytest.raises(ExtractionError) as err:
        parse_model_output(text)
    assert err.value.code == "invalid_model_output"


def test_empty_list_is_no_medications_found():
    with pytest.raises(ExtractionError) as err:
        parse_model_output(reply([]))
    assert err.value.code == "no_medications_found"


def test_heading_lines_are_not_medicines():
    result = parse_model_output(reply([{"raw_text": "Rx", "brand_name": "Rx"},
                                       {"raw_text": "Tab. Napa 500mg", "brand_name": "Napa"}]))
    assert [d["brand_name"] for d in result.drafts] == ["Napa"]
    with pytest.raises(ExtractionError):
        parse_model_output(reply([{"raw_text": "Advice:", "brand_name": ""}]))


def test_a_personal_data_line_is_dropped_not_stored():
    result = parse_model_output(reply([{"raw_text": "Name: Rahim Uddin", "brand_name": ""},
                                       {"raw_text": "Napa", "brand_name": "Napa"}]))
    assert [d["brand_name"] for d in result.drafts] == ["Napa"]
    assert result.redactions.get("NAME") == 1  # a count only, never the text


def test_personal_data_in_strength_is_blanked():
    result = parse_model_output(reply([{"raw_text": "Napa", "brand_name": "Napa", "strength": "01712345678"}]))
    assert result.drafts[0]["strength"] == ""
    assert result.redactions.get("PHONE") == 1


def test_identical_lines_are_kept_once():
    line = {"raw_text": "Napa 500", "brand_name": "Napa", "strength": "500 mg", "frequency": "1+1+1"}
    result = parse_model_output(reply([line, dict(line, brand_name="NAPA"), line]))
    assert len(result.drafts) == 1
    assert result.duplicates_removed == 2


def test_same_medicine_with_a_different_schedule_is_kept_twice():
    result = parse_model_output(reply([{"raw_text": "Napa", "brand_name": "Napa", "frequency": "1+0+0"},
                                       {"raw_text": "Napa", "brand_name": "Napa", "frequency": "0+0+1"}]))
    assert len(result.drafts) == 2


def test_fields_are_length_capped_and_control_characters_removed():
    result = parse_model_output(reply([{"brand_name": "A" * 300, "strength": "5\x00\x07 mg"}]))
    assert len(result.drafts[0]["brand_name"]) == MAX_LEN["brand_name"]
    assert result.drafts[0]["strength"] == "5 mg"


def test_too_many_lines_are_truncated_and_flagged():
    meds = [{"raw_text": f"Medx{i} 500", "brand_name": f"Medx{i}"} for i in range(MAX_DRAFTS + 5)]
    result = parse_model_output(reply(meds))
    assert len(result.drafts) == MAX_DRAFTS
    assert result.truncated is True


def test_unknown_legibility_value_becomes_unknown():
    result = parse_model_output(reply([{"brand_name": "Napa"}], legibility="excellent"))
    assert result.legibility == "unknown"

# ------------------------------------------------------------------------------------------------ strip mode (roadmap #4)
from ai.extraction.prescription import (  # noqa: E402
    DEFAULT_MODE, MODES, STRIP_SYSTEM_PROMPT, STRIP_USER_PROMPT, SYSTEM_PROMPT, USER_PROMPT, normalize_mode, prompts_for,
)


def strip_reply(meds, **extra):
    return json.dumps({"is_medicine_pack": True, "legibility": "clear", "medications": meds, **extra})


def test_modes_and_default():
    assert MODES == ("prescription", "strip") and DEFAULT_MODE == "prescription"
    assert normalize_mode(None) == normalize_mode("") == normalize_mode("  ") == "prescription"
    assert normalize_mode(" STRIP ") == "strip"


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        normalize_mode("barcode")
    with pytest.raises(ValueError):
        parse_model_output(strip_reply([{"brand_name": "Napa"}]), "barcode")


def test_prompts_follow_the_mode():
    assert prompts_for("prescription") == (SYSTEM_PROMPT, USER_PROMPT)
    assert prompts_for(None) == (SYSTEM_PROMPT, USER_PROMPT)
    assert prompts_for("strip") == (STRIP_SYSTEM_PROMPT, STRIP_USER_PROMPT)


def test_strip_prompt_keeps_the_safety_rules():
    low = STRIP_USER_PROMPT.lower()
    assert "do not guess" in low
    assert "never add a generic name" in low
    assert "never write usage or dose instructions" in low
    assert "is_medicine_pack" in STRIP_USER_PROMPT
    assert "never give medical advice" in STRIP_SYSTEM_PROMPT


def test_strip_reply_becomes_drafts_with_empty_frequency():
    result = parse_model_output(strip_reply([{"raw_text": "Napa 500 mg", "brand_name": "Napa", "strength": "500 mg",
                                             "frequency": "1+1+1"}]), "strip")
    assert result.mode == "strip"
    assert result.drafts == [{"raw_text": "Napa 500 mg", "brand_name": "Napa", "strength": "500 mg", "frequency": ""}]


def test_strip_reads_the_pack_flag_not_the_prescription_flag():
    # a model that answers with the prescription flag only is not following the strip prompt: it is not trusted as a pack
    with pytest.raises(ExtractionError) as err:
        parse_model_output(json.dumps({"is_medicine_pack": False, "medications": []}), "strip")
    assert err.value.code == "not_a_prescription"
    ok = parse_model_output(json.dumps({"is_prescription": False, "medications": [{"brand_name": "Napa"}]}), "strip")
    assert len(ok.drafts) == 1


def test_prescription_mode_still_ignores_the_pack_flag():
    result = parse_model_output(json.dumps({"is_medicine_pack": False, "is_prescription": True,
                                            "medications": [{"brand_name": "Napa"}]}))
    assert result.mode == "prescription" and len(result.drafts) == 1


def test_default_parse_is_unchanged_for_prescriptions():
    result = parse_model_output(reply([{"raw_text": "Napa", "brand_name": "Napa", "frequency": "1+0+1"}]))
    assert result.mode == "prescription"
    assert result.drafts[0]["frequency"] == "1+0+1"


@pytest.mark.parametrize("line", ["Batch", "EXP.", "MRP", "Mfg Date", "ব্যাচ"])
def test_pack_labels_are_not_medicines_in_strip_mode(line):
    result = parse_model_output(strip_reply([{"raw_text": line, "brand_name": line},
                                             {"raw_text": "Napa 500 mg", "brand_name": "Napa"}]), "strip")
    assert [d["brand_name"] for d in result.drafts] == ["Napa"]


def test_pack_labels_are_only_filtered_in_strip_mode():
    result = parse_model_output(reply([{"raw_text": "Batch", "brand_name": "Batch"}]))
    assert [d["brand_name"] for d in result.drafts] == ["Batch"]  # prescription behaviour is untouched


def test_strip_repeated_foil_text_is_kept_once():
    line = {"raw_text": "Napa 500 mg", "brand_name": "Napa", "strength": "500 mg"}
    result = parse_model_output(strip_reply([line, line, line]), "strip")
    assert len(result.drafts) == 1 and result.duplicates_removed == 2


def test_strip_two_medicines_on_one_box_are_both_kept():
    result = parse_model_output(strip_reply([{"brand_name": "Napa"}, {"brand_name": "Seclo"}]), "strip")
    assert [d["brand_name"] for d in result.drafts] == ["Napa", "Seclo"]


def test_strip_empty_list_is_no_medications_found():
    with pytest.raises(ExtractionError) as err:
        parse_model_output(strip_reply([]), "strip")
    assert err.value.code == "no_medications_found"


def test_strip_still_redacts_personal_data():
    result = parse_model_output(strip_reply([{"raw_text": "Name: Rahim Uddin", "brand_name": ""},
                                             {"brand_name": "Napa"}]), "strip")
    assert [d["brand_name"] for d in result.drafts] == ["Napa"]


def test_extract_from_image_uses_the_mode_prompt_and_records_usage(monkeypatch):
    from ai.extraction import prescription
    from ai.llm import router, usage

    seen = {}

    def fake_vision(prompt, *, image, media_type, system="", max_tokens=1500):
        seen.update(prompt=prompt, system=system)
        usage.record("cloud", "test-model", 100, 40)
        return router.VisionReply(strip_reply([{"brand_name": "Napa", "strength": "500 mg"}]), "cloud", "test-model")

    monkeypatch.setattr(prescription, "vision_complete", fake_vision)
    monkeypatch.setattr(usage, "load_pricing", lambda: {"test-model": {"input": 1.0, "output": 2.0}})

    result = prescription.extract_from_image(b"img", "image/jpeg", "strip")
    assert seen["prompt"] == STRIP_USER_PROMPT and seen["system"] == STRIP_SYSTEM_PROMPT
    assert result.mode == "strip" and result.model == "test-model"
    assert result.usage["input_tokens"] == 100 and result.usage["output_tokens"] == 40
    assert result.usage["cost_usd"] == pytest.approx((100 * 1.0 + 40 * 2.0) / 1_000_000)

    seen.clear()
    prescription.extract_from_image(b"img", "image/jpeg")  # default mode: the existing prescription prompt
    assert seen["prompt"] == USER_PROMPT


def test_extract_from_image_rejects_a_bad_mode_before_any_model_call(monkeypatch):
    from ai.extraction import prescription

    def boom(*args, **kwargs):
        raise AssertionError("the model must not be called")

    monkeypatch.setattr(prescription, "vision_complete", boom)
    with pytest.raises(ValueError):
        prescription.extract_from_image(b"img", "image/jpeg", "barcode")