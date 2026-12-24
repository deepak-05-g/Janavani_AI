"""Generate Kannada question and normalized confirmation read-back messages."""

import re

from ai_engine.forms.extractor import _strip_wrappers
from ai_engine.forms.models import FieldValue, FieldValues, Question
from ai_engine.forms.schema import FormTemplate

from .normalizer import (
    latin_to_kannada_phonetic,
    number_to_kannada_words,
    survey_to_kannada_words,
)

_KANNADA_CHAR = re.compile(r"[\u0c80-\u0cff]")


def _kannada_alias(template: FormTemplate, field_id: str, canonical: str) -> str | None:
    rule = template.properties.get(field_id)
    if rule is None:
        return None
    for phrase in rule.aliases.get(canonical, ()):
        if _KANNADA_CHAR.search(phrase):
            return phrase
    return None


def _matches_kannada_source(template: FormTemplate, field_id: str, value: FieldValue, kannada_source: str | None) -> str | None:
    if not kannada_source or not _KANNADA_CHAR.search(kannada_source):
        return None
    from ai_engine.forms import FormEngine

    engine = FormEngine(template)
    extracted = engine.extract(field_id, kannada=kannada_source)
    if extracted.status != "needs_confirmation" or extracted.values.get(field_id) != value:
        return None
    stripped = _strip_wrappers(" ".join(kannada_source.strip().rstrip(".?!।").split()), template.properties[field_id])
    return stripped if _KANNADA_CHAR.search(stripped) else None


def _value_in_kannada(
    template: FormTemplate,
    field_id: str,
    value: FieldValue,
    *,
    kannada_source: str | None = None,
) -> str:
    rule = template.properties.get(field_id)
    if rule and rule.extractor == "survey":
        return survey_to_kannada_words(str(value))
    if rule and rule.type in ("integer", "number"):
        return number_to_kannada_words(value)
    if isinstance(value, str):
        if alias := _kannada_alias(template, field_id, value):
            return alias
        if matched_kn := _matches_kannada_source(template, field_id, value, kannada_source):
            return matched_kn
        if _KANNADA_CHAR.search(value):
            return value
        return latin_to_kannada_phonetic(value)
    return number_to_kannada_words(value)


def format_kannada_question(question: Question) -> str:
    """Return the Kannada question text for synthesis or caching."""
    return " ".join(question.kannada_question.split())


def format_kannada_confirmation(
    field_id: str,
    values: FieldValues,
    template: FormTemplate,
    *,
    kannada_source: str | None = None,
) -> str:
    """Generate a Kannada confirmation read-back message from normalized field values."""
    if field_id not in values:
        raise ValueError(f"Normalized values do not include {field_id!r}.")

    val_kn = _value_in_kannada(template, field_id, values[field_id], kannada_source=kannada_source)

    if field_id == "applicant_name":
        return f"ನಿಮ್ಮ ಹೆಸರು {val_kn}. ಇದು ಸರಿಯೇ?"
    if field_id == "age":
        return f"ನಿಮ್ಮ ವಯಸ್ಸು {val_kn} ವರ್ಷ. ಇದು ಸರಿಯೇ?"
    if field_id == "village":
        return f"ನಿಮ್ಮ ಗ್ರಾಮ {val_kn}. ಇದು ಸರಿಯೇ?"
    if field_id == "district":
        return f"ನಿಮ್ಮ ಜಿಲ್ಲೆ {val_kn}. ಇದು ಸರಿಯೇ?"
    if field_id == "survey_number":
        return f"ನಿಮ್ಮ ಜಮೀನಿನ ಸರ್ವೆ ಸಂಖ್ಯೆ {val_kn}. ಇದು ಸರಿಯೇ?"
    if field_id == "land_area":
        unit = values.get("land_unit")
        if unit is not None:
            unit_kn = _value_in_kannada(template, "land_unit", unit, kannada_source=kannada_source)
            return f"ನಿಮ್ಮ ಜಮೀನು {val_kn} {unit_kn}. ಇದು ಸರಿಯೇ?"
        return f"ನಿಮ್ಮ ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ {val_kn}. ಇದು ಸರಿಯೇ?"
    if field_id == "land_unit":
        return f"ನಿಮ್ಮ ಜಮೀನಿನ ಅಳತೆ {val_kn}. ಇದು ಸರಿಯೇ?"
    if field_id == "crop_type":
        return f"ನಿಮ್ಮ ಬೆಳೆ {val_kn}. ಇದು ಸರಿಯೇ?"
    if field_id == "requested_loan_amount":
        return f"ನಿಮಗೆ ಬೇಕಾದ ಸಾಲ {val_kn} ರೂಪಾಯಿ. ಇದು ಸರಿಯೇ?"
    if field_id == "loan_purpose":
        return f"ಸಾಲದ ಉದ್ದೇಶ {val_kn}. ಇದು ಸರಿಯೇ?"

    label = latin_to_kannada_phonetic(template.properties[field_id].title)
    return f"{label} {val_kn}. ಇದು ಸರಿಯೇ?"
