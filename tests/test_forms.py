import json
from pathlib import Path

import pytest

pytest.importorskip("pydantic", reason="Install ai_engine/forms/requirements.txt for form tests.")
pytest.importorskip("indic_transliteration")

from pydantic import ValidationError

from ai_engine.forms import FormEngine, FormSession, FormTemplate, load_template

CASES_PATH = Path(__file__).with_name("fixtures") / "agricultural_loan_kannada.jsonl"
CASES = [json.loads(line) for line in CASES_PATH.read_text(encoding="utf-8").splitlines()]


@pytest.fixture(scope="module")
def engine():
    return FormEngine()


def test_fixture_coverage_and_unique_ids(engine):
    assert len({row["id"] for row in CASES}) == len(CASES)
    assert sum(bool(case["expected"]) for case in CASES) >= 50
    assert {row["field"] for row in CASES} == set(engine.template.properties)


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_manually_labeled_kannada_answers(engine, case):
    result = engine.extract(case["field"], kannada=case["kn"])
    payload = json.loads(result.model_dump_json())
    assert payload["values"] == case["expected"]
    assert payload["status"] == ("needs_confirmation" if case["expected"] else "needs_correction")
    assert payload["kannada"]["status"] == case.get("source_status", "valid")
    assert payload["comparison"] == "not_compared"
    assert payload["question"]["field_id"] == case["field"]
    assert payload["prompt_kn"]


@pytest.mark.parametrize(("field", "english", "expected"), [
    ("age", "I am forty-two years old.", {"age": 42}),
    ("land_area", "half an acre", {"land_area": 0.5, "land_unit": "acres"}),
    ("land_area", "one and a quarter hectares", {"land_area": 1.25, "land_unit": "hectares"}),
    ("land_area", "I have two and a half acres of land.", {"land_area": 2.5, "land_unit": "acres"}),
    ("land_area", "three quarters of land", {"land_area": 0.75}),
    ("land_area", "an acre", {"land_area": 1.0, "land_unit": "acres"}),
    ("land_area", "2 3/4 acres", {"land_area": 2.75, "land_unit": "acres"}),
    ("land_area", "2.5acres", {"land_area": 2.5, "land_unit": "acres"}),
    ("requested_loan_amount", "Fifty thousand rupees.", {"requested_loan_amount": 50000}),
    ("requested_loan_amount", "INR 1,25,000", {"requested_loan_amount": 125000}),
    ("requested_loan_amount", "One and a half lakh rupees", {"requested_loan_amount": 150000}),
    ("requested_loan_amount", "half a lakh rupees", {"requested_loan_amount": 50000}),
    ("requested_loan_amount", "a quarter of a lakh", {"requested_loan_amount": 25000}),
    ("requested_loan_amount", "one lakh and fifty thousand", {"requested_loan_amount": 150000}),
    ("requested_loan_amount", "One hundred and five rupees", {"requested_loan_amount": 105}),
    ("survey_number", "survey number is zero zero seven slash two", {"survey_number": "007/2"}),
    ("crop_type", "corn", {"crop_type": "Maize"}),
    ("district", "Mysore District", {"district": "Mysuru"}),
    ("loan_purpose", "I need a loan to buy a solar pump.", {"loan_purpose": "Buy a solar pump"}),
])
def test_extracts_from_english_without_kannada(engine, field, english, expected):
    result = engine.extract(field, english=english)
    assert result.status == "needs_confirmation" and result.values == expected


@pytest.mark.parametrize(("field", "text", "issue"), [
    ("requested_loan_amount", "$5,000", "invalid"),
    ("requested_loan_amount", "five dollars", "invalid"),
    ("requested_loan_amount", "around 50,000 rupees", "ambiguous"),
    ("requested_loan_amount", "1 lakh 2 lakh", "ambiguous"),
    ("land_area", "0.00001 acres", "invalid"),
    ("land_area", "2 - 3 acres", "ambiguous"),
    ("land_area", "2 acres 3 acres", "ambiguous"),
    ("land_area", "2 acres and hectares", "ambiguous"),
    ("age", "a", "invalid"),
    ("age", "twenty three not thirty", "invalid"),
    ("age", "plus 23 or 24", "ambiguous"),
    ("village", "unknown", "missing"),
    ("applicant_name", "Ramesh and Suresh", "ambiguous"),
    ("land_unit", "acres and guntas", "ambiguous"),
])
def test_rejects_ambiguous_or_invalid_english(engine, field, text, issue):
    result = engine.extract(field, english=text)
    assert result.status == "needs_correction"
    assert result.english.status == issue
    assert result.values == {}


@pytest.mark.parametrize(("field", "kn", "en", "differ"), [
    ("land_area", "ಎರಡೂವರೆ ಎಕರೆ", "2.5 acres", []),
    ("land_area", "ಎರಡೂವರೆ ಎಕರೆ", "three acres", ["land_area"]),
    ("land_area", "ಎರಡೂವರೆ ಎಕರೆ", "2.5 hectares", ["land_unit"]),
    ("land_area", "ಎರಡು ಎಕರೆ", "three hectares", ["land_area", "land_unit"]),
    ("age", "ಮೂವತ್ತು ವರ್ಷ", "130 years old", ["age"]),
    ("survey_number", "೦೦೭/೦೨", "7/02", ["survey_number"]),
    ("survey_number", "೦೦೭/೦೨a", "007/02A", ["survey_number"]),
    ("survey_number", "೦೦೭/೦೨", "007/02", []),
    ("requested_loan_amount", "ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ", "5,000 rupees", ["requested_loan_amount"]),
    ("applicant_name", "ನೀಲಾ", "Blue", ["applicant_name"]),
    ("village", "ಶಿವಪುರ", "Shivapura", []),
    ("crop_type", "ಭತ್ತ", "rice", []),
])
def test_compares_each_field_and_related_unit(engine, field, kn, en, differ):
    result = engine.extract(field, kannada=kn, english=en)
    assert result.disagreements == differ
    assert result.comparison == ("disagree" if differ else "agree")
    assert result.status == ("needs_correction" if differ else "needs_confirmation")
    if differ:
        assert not result.values
        assert result.kannada.values and result.english.values


def test_translation_does_not_supply_missing_direct_value_or_unit(engine):
    missing_age = engine.extract("age", kannada="ಗೊತ್ತಿಲ್ಲ", english="thirty")
    assert missing_age.comparison == "inconclusive" and missing_age.status == "needs_correction"
    assert missing_age.values == {}

    area = engine.extract("land_area", kannada="ಎರಡೂವರೆ", english="2.5 acres")
    assert area.comparison == "inconclusive" and area.values == {"land_area": 2.5}
    assert area.english.values["land_unit"] == "acres"


def test_unmapped_kannada_purpose_can_use_english_for_review(engine):
    result = engine.extract(
        "loan_purpose", kannada="ಕುರಿ ಸಾಕಣೆಗಾಗಿ", english="I need a loan to raise sheep."
    )
    assert result.comparison == "inconclusive"
    assert result.kannada.status == "unsupported"
    assert result.status == "needs_confirmation" and result.values == {"loan_purpose": "Raise sheep"}
    negated = engine.extract("loan_purpose", kannada="ಬೀಜ ಖರೀದಿಸಲು ಅಲ್ಲ", english="Buy seeds")
    assert negated.kannada.status == "invalid"
    assert negated.status == "needs_correction" and not negated.values


def test_empty_input_asks_again_without_a_default(engine):
    result = engine.extract("village")
    assert result.status == "needs_correction" and not result.values
    assert result.question.kannada_question in result.prompt_kn


def test_question_workflow_holds_on_disagreement_and_requires_confirmation(engine):
    session = FormSession(engine)
    assert session.current_question.field_id == "applicant_name"
    first = session.submit(kannada="ನನ್ನ ಹೆಸರು ರಮೇಶ್", english="My name is Suresh")
    assert first.comparison == "disagree"
    with pytest.raises(ValueError, match="no valid proposal"):
        session.confirm()
    assert session.draft().confirmed == {}
    proposal = session.submit(kannada="ನನ್ನ ಹೆಸರು ರಮೇಶ್")
    proposal.values["applicant_name"] = "tampered caller result"
    assert session.confirm().confirmed == {"applicant_name": "Ramesh"}
    assert session.current_question.field_id == "age"
    assert session.submit(kannada="ಎರಡು ಎಕರೆ").status == "needs_correction"
    session.submit(kannada="ಮೂವತ್ತು")
    session.reject()
    with pytest.raises(ValueError, match="no valid proposal"):
        session.confirm()
    session.submit(kannada="ಮೂವತ್ತೆರಡು")
    session.submit(kannada="")
    with pytest.raises(ValueError, match="no valid proposal"):
        session.confirm()
    assert session.current_question.field_id == "age"


@pytest.mark.parametrize("with_unit", [True, False])
def test_completes_form_and_only_skips_an_explicitly_confirmed_unit(engine, with_unit):
    session = FormSession(engine)
    answers = ["ರಮೇಶ್", "ಮೂವತ್ತು", "ಶಿವಪುರ", "ಮಂಡ್ಯ", "೦೦೭/೦೨"]
    for answer in answers:
        review = session.submit(kannada=answer)
        assert review.status == "needs_confirmation"
        session.confirm()
    assert session.current_question.field_id == "land_area"
    session.submit(kannada="ಎರಡೂವರೆ ಎಕರೆ" if with_unit else "ಎರಡೂವರೆ")
    assert "land_area" not in session.draft().confirmed
    session.confirm()
    if not with_unit:
        assert session.current_question.field_id == "land_unit"
        session.submit(kannada="ಎಕರೆ")
        session.confirm()
    assert session.current_question.field_id == "crop_type"
    for answer in ("ಭತ್ತ", "ಒಂದು ಲಕ್ಷ", "ಬೀಜ ಖರೀದಿಸಲು"):
        session.submit(kannada=answer)
        completed = session.confirm()
    payload = json.loads(completed.model_dump_json())
    assert payload["complete"] and payload["current_question"] is None
    assert set(payload["confirmed"]) == set(engine.template.required)
    assert payload["confirmed"]["land_unit"] == "acres"
    assert payload["confirmed"]["survey_number"] == "007/02"
    with pytest.raises(ValueError, match="already complete"):
        session.submit(kannada="ಏನಾದರೂ")


def test_loads_reusable_schema_and_honors_its_validation(tmp_path):
    base = load_template().model_dump(by_alias=True, exclude_none=True)
    base["x-template-id"] = "custom"
    base["x-question-order"] = base["required"] = ["tools"]
    base["properties"] = {"tools": {
        "type": "integer", "title": "Number of tools", "x-question-kn": "ಉಪಕರಣಗಳು ಎಷ್ಟು?",
        "x-extractor": "number", "minimum": 1, "maximum": 3,
    }}
    schema_path = tmp_path / "custom.json"
    schema_path.write_text(json.dumps(base), encoding="utf-8")
    instance = FormSession(FormEngine(load_template(schema_path)))
    assert instance.submit(kannada="ನಾಲ್ಕು").status == "needs_correction"
    assert instance.submit(kannada="ಎರಡು").values == {"tools": 2}
    assert instance.confirm().complete
    base["x-question-order"] = ["unknown"]
    with pytest.raises(ValidationError, match="Question order"):
        FormTemplate.model_validate(base)
