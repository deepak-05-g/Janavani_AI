"""Normalize Kannada text, numbers, survey IDs, and Latin names for TTS synthesis."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from indic_transliteration import sanscript

from .errors import InvalidTtsInputError

_ONES = (
    "ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು",
    "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು",
)
_TEENS = (
    "ಹತ್ತು", "ಹನ್ನೊಂದು", "ಹನ್ನೆರಡು", "ಹದಿಮೂರು", "ಹದಿನಾಲ್ಕು",
    "ಹದಿನೈದು", "ಹದಿನಾರು", "ಹದಿನೇಳು", "ಹದಿನೆಂಟು", "ಹತ್ತೊಂಬತ್ತು",
)
_TENS = (
    "", "", "ಇಪ್ಪತ್ತು", "ಮೂವತ್ತು", "ನಲವತ್ತು",
    "ಐವತ್ತು", "ಅರವತ್ತು", "ಎಪ್ಪತ್ತು", "ಎಂಬತ್ತು", "ತೊಂಬತ್ತು",
)
_TENS_STEM = (
    "", "", "ಇಪ್ಪತ್ತ", "ಮೂವತ್ತ", "ನಲವತ್ತ",
    "ಐವತ್ತ", "ಅರವತ್ತ", "ಎಪ್ಪತ್ತ", "ಎಂಬತ್ತ", "ತೊಂಬತ್ತ",
)
_ONES_COMPOUND = (
    "", "ೊಂದು", "ೆರಡು", "ಮೂರು", "ನಾಲ್ಕು",
    "ೈದು", "ಾರು", "ೇಳು", "ೆಂಟು", "ೊಂಬತ್ತು",
)
_HUNDREDS = (
    "", "ನೂರು", "ಇನ್ನೂರು", "ಮುನ್ನೂರು", "ನಾನೂರು",
    "ಐನೂರು", "ಆರುನೂರು", "ಏಳುನೂರು", "ಎಂಟುನೂರು", "ಒಂಬೈನೂರು",
)
_HUNDREDS_PREFIX = (
    "", "ನೂರಾ", "ಇನ್ನೂರ", "ಮುನ್ನೂರ", "ನಾನೂರ",
    "ಐನೂರ", "ಆರುನೂರ", "ಏಳುನೂರ", "ಎಂಟುನೂರ", "ಒಂಬೈನೂರ",
)
_HALVES = {
    1: "ಒಂದೂವರೆ",
    2: "ಎರಡೂವರೆ",
    3: "ಮೂರೂವರೆ",
    4: "ನಾಲ್ಕೂವರೆ",
    5: "ಐದೂವರೆ",
    6: "ಆರೂವರೆ",
    7: "ಏಳೂವರೆ",
    8: "ಎಂಟೂವರೆ",
    9: "ಒಂಬತ್ತೂವರೆ",
}
_FRACTION_PREFIX = {
    1: "ಒಂದೂ",
    2: "ಎರಡೂ",
    3: "ಮೂರೂ",
    4: "ನಾಲ್ಕೂ",
    5: "ಐದೂ",
    6: "ಆರೂ",
    7: "ಏಳೂ",
    8: "ಎಂಟೂ",
    9: "ಒಂಬತ್ತೂ",
}
_LATIN_LETTER_KN = {
    "A": "ಎ", "B": "ಬಿ", "C": "ಸಿ", "D": "ಡಿ", "E": "ಇ", "F": "ಎಫ್",
    "G": "ಜಿ", "H": "ಹೆಚ್", "I": "ಐ", "J": "ಜೆ", "K": "ಕೆ", "L": "ಎಲ್",
    "M": "ಎಂ", "N": "ಎನ್", "O": "ಒ", "P": "ಪಿ", "Q": "ಕ್ಯೂ", "R": "ಆರ್",
    "S": "ಎಸ್", "T": "ಟಿ", "U": "ಯು", "V": "ವಿ", "W": "ಡಬ್ಲ್ಯೂ", "X": "ಎಕ್ಸ್",
    "Y": "ವೈ", "Z": "ಝೆಡ್",
}
_KANNADA_DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
_LATIN_WORD = re.compile(r"[A-Za-z]+")
_NUMERIC_TOKEN = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")


def _two_digit_kannada(n: int) -> str:
    if n < 10:
        return _ONES[n]
    if n < 20:
        return _TEENS[n - 10]
    tens, ones = divmod(n, 10)
    if ones == 0:
        return _TENS[tens]
    return _TENS_STEM[tens] + _ONES_COMPOUND[ones]


def _under_thousand_kannada(n: int) -> str:
    if n < 100:
        return _two_digit_kannada(n)
    hundreds, rem = divmod(n, 100)
    if rem == 0:
        return _HUNDREDS[hundreds]
    return f"{_HUNDREDS_PREFIX[hundreds]} {_two_digit_kannada(rem)}"


def integer_to_kannada_words(n: int) -> str:
    """Convert an integer into spoken Kannada words using Indian place values."""
    if n < 0:
        return f"ಮೈನಸ್ {integer_to_kannada_words(-n)}"
    if n == 0:
        return _ONES[0]

    parts: list[str] = []
    crores, rem = divmod(n, 10_000_000)
    if crores:
        parts.append(f"{integer_to_kannada_words(crores)} ಕೋಟಿ")
    lakhs, rem = divmod(rem, 100_000)
    if lakhs:
        parts.append(f"{_under_thousand_kannada(lakhs)} {'ಲಕ್ಷದ' if rem else 'ಲಕ್ಷ'}")
    thousands, rem = divmod(rem, 1_000)
    if thousands:
        parts.append(f"{_under_thousand_kannada(thousands)} {'ಸಾವಿರದ' if rem else 'ಸಾವಿರ'}")
    if rem:
        parts.append(_under_thousand_kannada(rem))
    return " ".join(parts)


def number_to_kannada_words(value: int | float | Decimal | str) -> str:
    """Convert an integer or decimal quantity into natural Kannada words."""
    try:
        dec = Decimal(str(value)).normalize()
    except (InvalidOperation, ValueError) as exc:
        raise InvalidTtsInputError(f"Cannot convert {value!r} into Kannada number words.") from exc
    if not dec.is_finite():
        raise InvalidTtsInputError("Numeric value must be finite.")
    if dec < 0:
        return f"ಮೈನಸ್ {number_to_kannada_words(-dec)}"

    whole = int(dec)
    frac = dec - Decimal(whole)
    if frac == 0:
        return integer_to_kannada_words(whole)
    if whole == 0:
        if frac == Decimal("0.5"):
            return "ಅರ್ಧ"
        if frac == Decimal("0.25"):
            return "ಕಾಲು"
        if frac == Decimal("0.75"):
            return "ಮುಕ್ಕಾಲು"
    if 1 <= whole <= 9:
        if frac == Decimal("0.5"):
            return _HALVES[whole]
        if frac == Decimal("0.25"):
            return f"{_FRACTION_PREFIX[whole]} ಕಾಲು"
        if frac == Decimal("0.75"):
            return f"{_FRACTION_PREFIX[whole]} ಮುಕ್ಕಾಲು"

    frac_str = format(dec, "f").split(".", 1)[1].rstrip("0")
    digit_words = " ".join(_ONES[int(ch)] for ch in frac_str)
    return f"{integer_to_kannada_words(whole)} ಪಾಯಿಂಟ್ {digit_words}"


def survey_to_kannada_words(survey: str) -> str:
    """Spell a survey identifier digit-by-digit and symbol-by-symbol in Kannada."""
    ascii_text = survey.translate(_KANNADA_DIGITS).strip()
    tokens: list[str] = []
    for ch in ascii_text:
        if ch.isdigit():
            tokens.append(_ONES[int(ch)])
        elif ch == "/":
            tokens.append("ಸ್ಲ್ಯಾಶ್")
        elif ch == "-":
            tokens.append("ಡ್ಯಾಶ್")
        elif ch.upper() in _LATIN_LETTER_KN:
            tokens.append(_LATIN_LETTER_KN[ch.upper()])
        elif "\u0c80" <= ch <= "\u0cff":
            tokens.append(ch)
    return " ".join(tokens)


def latin_to_kannada_phonetic(text: str) -> str:
    """Transliterate Latin text into Kannada script compatible with VitsTokenizer."""
    def replace_word(match: re.Match) -> str:
        word = match.group()
        if len(word) == 1:
            return _LATIN_LETTER_KN.get(word.upper(), "")
        rendered = sanscript.transliterate(word.lower(), sanscript.ITRANS, sanscript.KANNADA)
        # Keep only Kannada letters/marks so unsupported characters never become <unk>.
        cleaned = "".join(ch for ch in rendered if "\u0c80" <= ch <= "\u0cff")
        if cleaned:
            return cleaned
        return " ".join(_LATIN_LETTER_KN.get(ch.upper(), "") for ch in word).strip()

    return _LATIN_WORD.sub(replace_word, text)


def normalize_kannada_tts_text(text: str) -> str:
    """Normalize Kannada text, numbers, currency, and Latin fragments for local TTS."""
    if not isinstance(text, str):
        raise InvalidTtsInputError("TTS input must be a string.")
    if any(unicodedata.category(ch) in {"Cc", "Cs"} and ch not in "\t\n\r" for ch in text):
        raise InvalidTtsInputError("TTS input contains unsupported control characters.")

    cleaned = unicodedata.normalize("NFC", text).translate(_KANNADA_DIGITS)
    cleaned = cleaned.replace("₹", " ರೂಪಾಯಿ ")
    cleaned = _NUMERIC_TOKEN.sub(lambda m: f" {number_to_kannada_words(m.group())} ", cleaned)
    cleaned = latin_to_kannada_phonetic(cleaned)
    cleaned = " ".join(cleaned.split()).strip()

    if not any("\u0c80" <= ch <= "\u0cff" and unicodedata.category(ch).startswith("L") for ch in cleaned):
        raise InvalidTtsInputError("TTS input must contain speakable Kannada text.")
    return cleaned
