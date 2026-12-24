"""Round trips through the three shared templates using fictional data only."""
import json
from pathlib import Path

import pytest

pytest.importorskip("indic_transliteration")
from ai_engine.forms import FormEngine, FormSession, load_template
from ai_engine.pipeline.tts import format_kannada_confirmation

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = json.loads((ROOT / "fixtures/submissions.json").read_text())


def engine(key):
    return FormEngine(load_template(ROOT / f"packages/contracts/forms/{key}.v1.schema.json"))


@pytest.mark.parametrize("sample", SAMPLES)
def test_all_form_round_trips(sample):
    session = FormSession(engine(sample["template_id"]))
    for key in session.engine.template.question_order:
        assert session.current_question.field_id == key
        result = session.submit(english=str(sample["fields"][key]))
        assert result.status == "needs_confirmation"
        assert key not in session.draft().confirmed
        assert "ಸರಿಯೇ" in format_kannada_confirmation(key, result.values)
        session.confirm()
    assert session.draft().complete
    assert session.draft().confirmed == sample["fields"]


@pytest.mark.parametrize("text", ["2023-02-29", "2020-13-01", "01/02/2003", "2999-01-01"])
def test_ambiguous_or_invalid_dates(text):
    assert not engine("bank_account").extract("date_of_birth", english=text).values


def test_date_address_and_choices():
    bank = engine("bank_account")
    assert bank.extract("date_of_birth", kannada="೨೦೦೦/೨/೨೯").values == {"date_of_birth": "2000-02-29"}
    assert bank.extract("address", kannada="೦೦೭ ಮಂಡ್ಯ").values == {"address": "007 Mandya"}
    assert bank.extract("account_type", kannada="ಉಳಿತಾಯ ಖಾತೆ").values == {"account_type": "Savings"}
    assert engine("agricultural_insurance").extract("season", kannada="ಹಿಂಗಾರು").values == {"season": "Rabi"}
