# Form field extraction

The form engine takes the text for one question and returns a Pydantic result. Pass the original Kannada transcript, the English translation, or both. The [agricultural loan contract](../../packages/contracts/forms/agricultural_loan.v1.schema.json) defines all ten fields, their English labels, Kannada questions, and validation rules.

## Try one answer

Install the pinned dependencies in a Python virtual environment from the repository root.

```bash
python -m pip install -r ai_engine/forms/requirements.txt
```

```python
from ai_engine.forms import FormEngine

result = FormEngine().extract(
    "land_area",
    kannada="ಎರಡೂವರೆ ಎಕರೆ",
    english="two and a half acres",
)
print(result.model_dump_json(indent=2))
```

Both inputs produce `{"land_area": 2.5, "land_unit": "acres"}`. The result reports `comparison="agree"` and `status="needs_confirmation"`. If the English input says hectares, the result flags `land_unit`, keeps the two interpretations visible, and asks for a corrected answer.

## Collect a form in order

```python
from ai_engine.forms import FormSession

session = FormSession()
print(session.current_question.kannada_question)
result = session.submit(kannada="ನನ್ನ ಹೆಸರು ರಮೇಶ್")
print(result.model_dump_json(indent=2))
# Call this after the user explicitly confirms the result.
draft = session.confirm()
print(draft.model_dump_json(indent=2))
```

Call `submit()` again to correct an answer, or call `reject()` to discard the proposal. The current question stays active until a valid proposal is confirmed. An explicitly stated area and unit can be confirmed together. If the answer gives only the area, the separate unit question remains. The draft contains confirmed fields only.

With voice input, supply `SpeechRecognizer.transcribe(wav_path)` as `kannada` and, when available, `Translator.translate(transcript)` as `english`. The form engine processes text locally and can run on the transcript alone. [Speech guide](../asr/README.md) · [Translation guide](../translation/README.md)

## Extraction and validation

| Field | Rules |
| --- | --- |
| Name, village, district | Remove known question phrases. Romanize Kannada names with Sanscript, including common consonant and nasal spellings, and preserve typed Latin spelling. District aliases map known spelling variants such as Mysore and Mysuru to one value. Unknown district names can be romanized and reviewed. |
| Age | A whole number from 18 through 120. These bounds are for the demonstration template. |
| Survey number | Preserve leading zeroes, case, slashes, hyphens, and spacing around separators. Kannada digits map one by one to ASCII digits. Explicitly spoken digits and separators can also be assembled as text. |
| Land area and unit | The area is positive, at most 1,000,000, and representable to four decimal places. Unit aliases normalize to `acres` or `hectares`. The engine keeps the unit stated by the user. |
| Crop | Match Kannada and English aliases to one supported crop. Multiple choices or an unfamiliar crop require a clearer answer. |
| Loan amount | A positive whole number of INR rupees. Accept Kannada digits, Western and Indian comma grouping, spoken quantities such as `fifty thousand` and `one lakh`, and explicit fractions that resolve to whole rupees. |
| Loan purpose | Use the common bilingual phrases listed in the template or take a clear English description. For an unfamiliar Kannada purpose, an available English translation can be proposed with an inconclusive comparison and explicit review. |

Numeric parsing uses `Decimal` arithmetic. The parser reads the complete number phrase, including scales, decimals, halves, and quarters. A rejected phrase produces a reason. Approximate answers, ranges, alternatives, and blanks ask for a correction. Proper names are Romanized for review, since a person's preferred English spelling can differ. [Sanscript](https://github.com/indic-transliteration/indic_transliteration_py)

Each source is extracted and validated separately. `agree` means both produced the same valid keys and values. `disagree` lists fields with conflicting values. `inconclusive` indicates missing, invalid, unsupported, or unequal coverage between sources. `not_compared` means there was no pair of inputs to compare. A missing value in a supplied Kannada answer stays missing, including when the English text happens to contain a value. Pydantic models expose both interpretations, the proposed values, and the Kannada confirmation or correction prompt. [Pydantic models](https://docs.pydantic.dev/latest/concepts/models/)

## Add a form template

Add another versioned JSON Schema file under `packages/contracts/forms/` and load it with `FormEngine(load_template(path))`. Use standard JSON Schema type, enum, pattern, and bound keywords. Use the `x-` annotations for question order, Kannada prompts, extractor selection, phrases, aliases, and an optional related unit. The loader validates the annotations and the engine rejects aliases assigned to two different choices. [JSON Schema objects](https://json-schema.org/understanding-json-schema/reference/object)

The [test-only corpus](../../tests/fixtures/agricultural_loan_kannada.jsonl) contains 95 manually labeled fictional Kannada answers. It is independent of the translation dataset and includes 66 expected extractions and 29 correction cases. Run `python -m pytest -q tests/test_forms.py` after installing the form dependencies and Pytest.
