"""Parse explicit Kannada and English quantities using decimal arithmetic."""

import re
from decimal import Decimal, localcontext

from .errors import ParseError

_EN_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_KN_SMALL = (
    "ಸೊನ್ನೆ ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು ಹತ್ತು ಹನ್ನೊಂದು "
    "ಹನ್ನೆರಡು ಹದಿಮೂರು ಹದಿನಾಲ್ಕು ಹದಿನೈದು ಹದಿನಾರು ಹದಿನೇಳು ಹದಿನೆಂಟು ಹತ್ತೊಂಬತ್ತು"
).split()
DIGIT_WORDS = {
    **{word: i for i, word in enumerate(_EN_SMALL[:10])},
    **{word: i for i, word in enumerate(_KN_SMALL[:10])},
    "ಶೂನ್ಯ": 0,
    "ಝೀರೋ": 0,
    "ಒಂದ್": 1,
}
_SMALL = {
    **DIGIT_WORDS,
    **{word: i for i, word in enumerate(_EN_SMALL)},
    **{word: i for i, word in enumerate(_KN_SMALL)},
}
_EN_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_KN_TENS = "ಇಪ್ಪತ್ತು ಮೂವತ್ತು ನಲವತ್ತು ಐವತ್ತು ಅರವತ್ತು ಎಪ್ಪತ್ತು ಎಂಬತ್ತು ತೊಂಬತ್ತು".split()
_KN_TENS_STEMS = [word[:-1] for word in _KN_TENS]
_KN_TENS_SUFFIXES = ("ೊಂದು", "ೆರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ೈದು", "ಾರು", "ೇಳು", "ೆಂಟು", "ೊಂಬತ್ತು")
for base, (en, kn, stem) in enumerate(zip(_EN_TENS, _KN_TENS, _KN_TENS_STEMS), 2):
    _SMALL[en] = _SMALL[kn] = _SMALL[stem] = base * 10
    for i, suffix in enumerate(_KN_TENS_SUFFIXES, 1):
        _SMALL[stem + suffix] = base * 10 + i

_SCALES = {
    "hundred": 100, "hundreds": 100, "ನೂರು": 100, "ನೂರ": 100,
    "thousand": 1_000, "thousands": 1_000, "ಸಾವಿರ": 1_000, "ಸಾವಿರದ": 1_000,
    "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "ಲಕ್ಷ": 100_000, "ಲಕ್ಷದ": 100_000,
    "crore": 10_000_000, "crores": 10_000_000, "ಕೋಟಿ": 10_000_000,
}
_HUNDREDS = {
    "ಇನ್ನೂರು": 2, "ಇನ್ನೂರ": 2, "ಮುನ್ನೂರು": 3, "ಮೂನ್ನೂರು": 3,
    "ನಾನೂರು": 4, "ಐನೂರು": 5, "ಆರುನೂರು": 6, "ಏಳುನೂರು": 7,
    "ಎಂಟುನೂರು": 8, "ಒಂಬೈನೂರು": 9, "ಒಂಬತ್ತುನೂರು": 9,
}
_HALVES = {
    word: Decimal(i) + Decimal("0.5")
    for i, word in enumerate(
        ("ಒಂದೂವರೆ", "ಎರಡೂವರೆ", "ಮೂರೂವರೆ", "ನಾಲ್ಕೂವರೆ", "ಐದೂವರೆ",
         "ಆರೂವರೆ", "ಏಳೂವರೆ", "ಎಂಟೂವರೆ", "ಒಂಬತ್ತೂವರೆ"), 1
    )
}
_FRACTIONS = {
    "half": Decimal("0.5"), "a half": Decimal("0.5"), "one half": Decimal("0.5"),
    "quarter": Decimal("0.25"), "a quarter": Decimal("0.25"), "one quarter": Decimal("0.25"),
    "one fourth": Decimal("0.25"), "three quarters": Decimal("0.75"),
    "three fourths": Decimal("0.75"),
    "ಅರ್ಧ": Decimal("0.5"), "ಅರೆ": Decimal("0.5"), "ಕಾಲು": Decimal("0.25"),
    "ಮುಕ್ಕಾಲು": Decimal("0.75"),
}
_FRACTION_WHOLES = {
    "ಒಂದೂ": "ಒಂದು", "ಎರಡೂ": "ಎರಡು", "ಮೂರೂ": "ಮೂರು", "ನಾಲ್ಕೂ": "ನಾಲ್ಕು",
    "ಐದೂ": "ಐದು", "ಆರೂ": "ಆರು", "ಏಳೂ": "ಏಳು", "ಎಂಟೂ": "ಎಂಟು", "ಒಂಬತ್ತೂ": "ಒಂಬತ್ತು",
}
_VULGAR = {"¼": Decimal("0.25"), "½": Decimal("0.5"), "¾": Decimal("0.75")}
_CONJUNCTIONS = {"and", "ಮತ್ತು"}
_DECIMAL_WORDS = {"point", "dot", "ಪಾಯಿಂಟ್", "ಬಿಂದು", "ದಶಮಾಂಶ"}
_DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
_LITERAL = re.compile(r"-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?|-?\.[0-9]+")


def ascii_digits(text: str) -> str:
    """Convert individual Kannada digits while keeping identifier punctuation."""
    return text.translate(_DIGITS)


def _integer_words(words: list[str]) -> int:
    if len(words) == 1 and words[0] in _SMALL:
        return _SMALL[words[0]]
    if len(words) == 2 and words[0] in _SMALL and words[1] in DIGIT_WORDS:
        tens = _SMALL[words[0]]
        if 20 <= tens <= 90 and tens % 10 == 0 and DIGIT_WORDS[words[1]] > 0:
            return tens + DIGIT_WORDS[words[1]]
    if len(words) > 1 and all(word in _SMALL or word.isascii() and word.isdigit() for word in words):
        raise ParseError("ambiguous", "More than one number was given.")
    raise ParseError("invalid", "Could not read one complete number.")


def _quantity(words: list[str]) -> Decimal:
    text = " ".join(words)
    if not text:
        raise ParseError("missing", "A number is required.")
    if _LITERAL.fullmatch(text):
        return Decimal(text.replace(",", ""))
    if text in _HALVES:
        return _HALVES[text]
    if text in _FRACTIONS:
        return _FRACTIONS[text]
    if match := re.fullmatch(r"(-?)([0-9]+)?\s*([¼½¾])", text):
        sign, whole, fraction = match.groups()
        result = Decimal(whole or "0") + _VULGAR[fraction]
        return -result if sign else result
    if match := re.fullmatch(r"(-?)(?:([0-9]+)\s+)?([1-3])\s*/\s*([24])", text):
        sign, whole, numerator, denominator = match.groups()
        if int(numerator) >= int(denominator):
            raise ParseError("invalid", "Use a proper half or quarter fraction.")
        result = Decimal(whole or "0") + Decimal(numerator) / Decimal(denominator)
        return -result if sign else result

    points = [index for index, word in enumerate(words) if word in _DECIMAL_WORDS]
    if points:
        if len(points) != 1:
            raise ParseError("ambiguous", "Give a number with one decimal point.")
        index = points[0]
        whole = _quantity(words[:index]) if index else Decimal(0)
        digits = []
        for word in words[index + 1:]:
            if word in DIGIT_WORDS:
                digits.append(str(DIGIT_WORDS[word]))
            elif word.isascii() and word.isdigit():
                digits.append(word)
            else:
                raise ParseError("invalid", "Say the digits after the decimal point individually.")
        if not digits or whole != whole.to_integral_value():
            raise ParseError("invalid", "A decimal needs digits after a whole number and point.")
        value = Decimal("0." + "".join(digits))
        return whole - value if whole.is_signed() else whole + value

    for phrase, fraction in sorted(_FRACTIONS.items(), key=lambda item: len(item[0]), reverse=True):
        if not text.endswith(" " + phrase):
            continue
        prefix = words[:-len(phrase.split())]
        if prefix[-1] in _CONJUNCTIONS:
            whole = _quantity(prefix[:-1])
        elif prefix[-1] in _FRACTION_WHOLES and phrase in {"ಅರ್ಧ", "ಅರೆ", "ಕಾಲು", "ಮುಕ್ಕಾಲು"}:
            whole = _quantity([*prefix[:-1], _FRACTION_WHOLES[prefix[-1]]])
        else:
            continue
        if whole != whole.to_integral_value():
            raise ParseError("invalid", "Combine a fraction with one whole number.")
        return whole - fraction if whole.is_signed() else whole + fraction

    return Decimal(_integer_words(words))


def parse_number(text: str) -> Decimal:
    text = ascii_digits(text.casefold()).replace("−", "-")
    if len(text) > 80:
        raise ParseError("invalid", "Give one short number.")
    text = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", text)
    words = []
    for word in text.split():
        if word in _HUNDREDS:
            words.extend((str(_HUNDREDS[word]), "ನೂರು"))
        else:
            words.append(word)
    with localcontext() as context:
        context.prec = 100
        return _parse_groups(words)


def _parse_groups(words: list[str]) -> Decimal:
    total = Decimal(0)
    previous_scale = None
    start = 0
    for index, word in enumerate(words):
        scale = _SCALES.get(word)
        if scale is None:
            continue
        segment = words[start:index]
        if segment and segment[0] in _CONJUNCTIONS and start:
            segment = segment[1:]
        if previous_scale is not None and (scale >= previous_scale or not segment):
            raise ParseError("ambiguous", "Number scales must be given once in descending order.")
        if len(segment) > 1 and segment[-1] == "a":
            fraction = segment[:-2] if segment[-2] == "of" else segment[:-1]
            if " ".join(fraction) in _FRACTIONS:
                segment = fraction
        coefficient = Decimal(1) if not segment or segment == ["a"] else _quantity(segment)
        contribution = coefficient * scale
        if contribution < 0 or previous_scale is not None and contribution >= previous_scale:
            raise ParseError("invalid", "The scale and number group do not fit together.")
        total += contribution
        start = index + 1
        previous_scale = scale

    remainder = words[start:]
    if remainder and remainder[0] in _CONJUNCTIONS and start:
        remainder = remainder[1:]
        if not remainder:
            raise ParseError("missing", "The number is incomplete after the conjunction.")
    if remainder or not start:
        value = _quantity(remainder)
        if previous_scale is not None and not 0 <= value < previous_scale:
            raise ParseError("ambiguous", "Give a single number with each place value stated once.")
        total += value
    return total
