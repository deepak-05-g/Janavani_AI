"""Extract and compare only the field requested by the form."""

import re
import unicodedata
from decimal import Decimal

from indic_transliteration import sanscript

from .errors import ParseError
from .models import ExtractionResult, FieldValue, SourceResult
from .numbers import DIGIT_WORDS, ascii_digits, parse_number
from .schema import FieldRule, FormTemplate, load_template

_WORD = r"\w\u0c80-\u0cff"
_MISSING = {
    "", "unknown", "none", "n/a", "no purpose", "nothing", "not applicable",
    "i don't know", "i do not know", "ಗೊತ್ತಿಲ್ಲ", "ತಿಳಿದಿಲ್ಲ", "ನನಗೆ ಗೊತ್ತಿಲ್ಲ",
}
_UNCERTAIN = (
    "or", "either", "maybe", "not sure", "about", "around", "approximately", "roughly",
    "ಅಥವಾ", "ಬಹುಶಃ", "ಸುಮಾರು", "ಅಂದಾಜು",
)
_NEGATED = ("not", "no", "ಅಲ್ಲ", "ಇಲ್ಲ", "ಬೇಡ")
_CURRENCIES = ("rupees", "rupee", "indian rupees", "inr", "rs.", "rs", "ರೂಪಾಯಿ", "ರೂಪಾಯಿಗಳು", "ರೂ.", "ರೂ")
_NAME_PART = r"[A-Za-z]+(?:[-'’][A-Za-z]+)*\.?"
_NAME = re.compile(fr"{_NAME_PART}(?: {_NAME_PART})*")
_KANNADA = re.compile(r"[\u0c80-\u0cff]+")
_LATIN = str.maketrans({"c": "ch", "ś": "sh", "ṣ": "sh", "ṅ": "ng"})


def _phrase_pattern(phrases) -> re.Pattern:
    alternatives = "|".join(re.escape(phrase) for phrase in sorted(phrases, key=len, reverse=True))
    return re.compile(fr"(?<![{_WORD}])(?:{alternatives})(?![{_WORD}])", flags=re.IGNORECASE)


_UNCERTAIN_PATTERN = _phrase_pattern(_UNCERTAIN)
_NEGATED_PATTERN = _phrase_pattern(_NEGATED)
_LIST_PATTERN = _phrase_pattern(("and", "ಮತ್ತು", "ಹಾಗೂ"))
_CURRENCY_PATTERN = _phrase_pattern(_CURRENCIES)
_SPOKEN_SEPARATOR = _phrase_pattern(("slash", "dash", "hyphen", "ಸ್ಲ್ಯಾಶ್", "ಡ್ಯಾಶ್", "ಹೈಫನ್"))
_NUMERIC_RANGE = re.compile(r"[0-9]\s*[-–—]\s*[0-9]|\b(?:to|through)\b|ರಿಂದ")


def _strip_wrappers(text: str, rule: FieldRule) -> str:
    for prefix in sorted(rule.prefixes, key=len, reverse=True):
        match = _phrase_pattern((prefix,)).match(text)
        if match:
            text = text[match.end():].lstrip(" :\t")
            break
    for suffix in sorted(rule.suffixes, key=len, reverse=True):
        match = next((match for match in _phrase_pattern((suffix,)).finditer(text)
                      if match.end() == len(text)), None)
        if match:
            text = text[:match.start()].rstrip(" :\t")
            break
    return text


class _Vocabulary:
    def __init__(self, rule: FieldRule):
        self.values = {}
        for canonical in dict.fromkeys((*rule.enum, *rule.aliases)):
            for phrase in (canonical, *rule.aliases.get(canonical, ())):
                key = unicodedata.normalize("NFC", phrase).casefold()
                if key in self.values and self.values[key] != canonical:
                    raise ValueError(f"Alias {phrase!r} refers to more than one choice.")
                self.values[key] = canonical
        self.pattern = _phrase_pattern(self.values) if self.values else None

    def matches(self, text: str) -> set[str]:
        if self.pattern is None:
            return set()
        return {self.values[match.group().casefold()] for match in self.pattern.finditer(text)}

    def remove(self, text: str) -> str:
        return self.pattern.sub(" ", text).strip() if self.pattern else text


def _romanize(text: str) -> str:
    def convert(match: re.Match) -> str:
        rendered = sanscript.transliterate(match.group(), sanscript.KANNADA, sanscript.IAST)
        # Kannada anusvara commonly reads as n before non-labial stops in Latin spellings.
        rendered = re.sub(r"[ṃṁ](?=[kgcjṭḍtd])", "n", rendered)
        plain = unicodedata.normalize("NFD", rendered.translate(_LATIN))
        return "".join(char for char in plain if not unicodedata.combining(char)).capitalize()

    return _KANNADA.sub(convert, text)


def _read_survey(text: str, rule: FieldRule) -> str:
    text = ascii_digits(text)
    if rule.pattern and re.fullmatch(rule.pattern, text):
        return text
    text = _SPOKEN_SEPARATOR.sub(
        lambda match: "/" if match.group().casefold() in {"slash", "ಸ್ಲ್ಯಾಶ್"} else "-",
        text,
    )
    result = []
    for part in re.split(r"([/-])", text):
        if part in {"/", "-"}:
            result.append(part)
            continue
        for word in part.split():
            if word.casefold() in DIGIT_WORDS:
                result.append(str(DIGIT_WORDS[word.casefold()]))
            elif re.fullmatch(r"[0-9]+[A-Za-z]?|[A-Za-z]", word):
                result.append(word)
            else:
                raise ParseError("invalid", "Type the survey number or say each digit and separator.")
    candidate = "".join(result)
    if rule.pattern and not re.fullmatch(rule.pattern, candidate):
        raise ParseError("invalid", "The survey number needs a digit group on each side of a separator.")
    if any(re.search(r"\d[ \t]+\d", part) for part in re.split(r"[/-]", text)):
        raise ParseError("ambiguous", "Type the survey number to preserve spacing between digits.")
    return candidate


def _json_value(raw: str | Decimal, rule: FieldRule) -> FieldValue:
    if isinstance(raw, str):
        return raw
    if rule.type == "integer" and raw == raw.to_integral_value():
        return int(raw)
    return float(raw)


class FormEngine:
    """Extract a proposed field update without saving it."""

    def __init__(self, template: FormTemplate | None = None):
        self.template = template if template is not None else load_template()
        self._vocabularies = {
            key: _Vocabulary(rule) for key, rule in self.template.properties.items()
        }

    def _read_values(self, field_id: str, text: str) -> dict[str, str | Decimal]:
        rule = self.template.properties[field_id]
        vocabulary = self._vocabularies[field_id]
        if rule.extractor == "date":
            parts = re.fullmatch(r"([0-9]{4})[-/ ]([0-9]{1,2})[-/ ]([0-9]{1,2})", ascii_digits(text))
            if not parts:
                raise ParseError("invalid", "Use year, month, day in that order.")
            year, month, day = parts.groups()
            return {field_id: f"{year}-{month.zfill(2)}-{day.zfill(2)}"}
        if rule.extractor == "address":
            return {field_id: _romanize(ascii_digits(text))}
        if rule.extractor == "name":
            if _LIST_PATTERN.search(text):
                raise ParseError("ambiguous", "Enter only one name for this field.")
            name = vocabulary.values.get(text.casefold()) or _romanize(text)
            if not _NAME.fullmatch(name):
                raise ParseError("invalid", "Enter a name using letters and normal name punctuation.")
            return {field_id: name}
        if rule.extractor == "survey":
            return {field_id: _read_survey(text, rule)}
        if rule.extractor == "choice":
            if exact := vocabulary.values.get(text.casefold()):
                return {field_id: exact}
            choices = vocabulary.matches(text)
            if len(choices) > 1 or choices and _LIST_PATTERN.search(text):
                raise ParseError("ambiguous", "More than one listed choice was heard.")
            if not choices:
                raise ParseError("unsupported", "No listed choice was recognized.")
            return {field_id: choices.pop()}
        if rule.extractor == "text":
            choice = vocabulary.values.get(text.casefold())
            if choice:
                return {field_id: choice}
            if _KANNADA.search(text):
                raise ParseError("unsupported", "This Kannada purpose needs an English translation or a clearer answer.")
            if not any(char.isalpha() for char in text):
                raise ParseError("invalid", "Describe what the loan will fund.")
            return {field_id: text[0].upper() + text[1:]}

        if _NUMERIC_RANGE.search(ascii_digits(text)):
            raise ParseError("ambiguous", "Give one exact quantity or amount.")
        text = re.sub(r"(?<=[0-9೦-೯¼½¾])(?=[A-Za-z\u0c80-\u0ce5])", " ", text)
        if rule.extractor == "currency":
            text = _CURRENCY_PATTERN.sub(" ", text).replace("₹", " ").strip()
        values = {}
        if rule.unit_field:
            units = self._vocabularies[rule.unit_field]
            choices = units.matches(text)
            if len(choices) > 1:
                raise ParseError("ambiguous", "Give the area in one land unit.")
            if choices:
                values[rule.unit_field] = choices.pop()
                text = units.remove(text)
                if text.casefold() in {"a", "an"}:
                    text = "one"
                else:
                    text = re.sub(r"\b(half|quarter)\s+an?$", r"\1", text, flags=re.IGNORECASE)
        return {field_id: parse_number(text), **values}

    def _source(self, field_id: str, answer: str | None) -> SourceResult | None:
        if answer is None:
            return None
        if not isinstance(answer, str) or len(answer) > 2_000:
            return SourceResult(status="invalid", detail="Provide one short text answer.")
        if any(unicodedata.category(char) in {"Cc", "Cs"} and char not in "\t\r\n" for char in answer):
            return SourceResult(status="invalid", detail="The answer contains an unsupported character.")
        rule = self.template.properties[field_id]
        text = unicodedata.normalize("NFC", answer).strip().rstrip(".?!।").strip()
        if rule.extractor != "survey":
            text = " ".join(text.split()).replace("’", "'")
        text = _strip_wrappers(text, rule)
        if text.casefold() in _MISSING:
            return SourceResult(status="missing", detail="The answer is missing.")
        if _UNCERTAIN_PATTERN.search(text):
            return SourceResult(status="ambiguous", detail="Give one exact answer.")
        if _NEGATED_PATTERN.search(text) and rule.extractor != "address":
            return SourceResult(status="invalid", detail="State the value you want to enter.")
        try:
            candidates = self._read_values(field_id, text)
        except ParseError as exc:
            return SourceResult(status=exc.state, detail=str(exc))

        normalized = {
            key: _json_value(value, self.template.properties[key]) for key, value in candidates.items()
        }
        for key, value in candidates.items():
            if detail := self.template.properties[key].validation_error(value):
                return SourceResult(status="invalid", values=normalized, detail=detail)
        return SourceResult(status="valid", values=normalized)

    def _same_value(self, key: str, left: FieldValue, right: FieldValue) -> bool:
        if isinstance(left, str) and isinstance(right, str) and self.template.properties[key].extractor != "survey":
            return left.casefold() == right.casefold()
        return left == right

    def extract(self, field_id: str, *, kannada: str | None = None, english: str | None = None) -> ExtractionResult:
        rule = self.template.properties[field_id]
        direct = self._source(field_id, kannada)
        translated = self._source(field_id, english)
        comparison = "not_compared"
        disagreements = []
        if direct is not None and translated is not None:
            disagreements = [
                key for key in direct.values if key in translated.values
                and not self._same_value(key, direct.values[key], translated.values[key])
            ]
            if disagreements:
                comparison = "disagree"
            elif direct.status == translated.status == "valid" and direct.values.keys() == translated.values.keys():
                comparison = "agree"
            else:
                comparison = "inconclusive"

        selected = direct if direct is not None else translated
        if direct and direct.status == "unsupported" and rule.extractor == "text":
            selected = translated
        ambiguous_translation = translated is not None and translated.status == "ambiguous"
        if disagreements:
            prompt = "ಕನ್ನಡ ಉತ್ತರ ಮತ್ತು ಇಂಗ್ಲಿಷ್ ಅನುವಾದ ಹೊಂದಿಕೆಯಾಗುತ್ತಿಲ್ಲ. ಮತ್ತೆ ಉತ್ತರಿಸಿ."
        elif selected is not None and selected.status == "valid" and not ambiguous_translation:
            prompt = "ದಯವಿಟ್ಟು ಈ ಮೌಲ್ಯವನ್ನು ಪರಿಶೀಲಿಸಿ ಮತ್ತು ದೃಢೀಕರಿಸಿ."
        else:
            prompt = f"ದಯವಿಟ್ಟು ಸರಿಯಾದ ಮೌಲ್ಯವನ್ನು ಮತ್ತೆ ನೀಡಿ. {rule.question_kn}"
        ready = not disagreements and not ambiguous_translation and selected is not None and selected.status == "valid"
        return ExtractionResult(
            question=rule.question(field_id),
            status="needs_confirmation" if ready else "needs_correction",
            comparison=comparison,
            values=selected.values if ready else {},
            kannada=direct, english=translated, disagreements=disagreements, prompt_kn=prompt,
        )
