"""Reproducible desktop evaluation for form extraction, audio checks, and provisioned MMS TTS."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_engine.asr.audio import load_wav
from ai_engine.asr.errors import SpeechRecognitionError
from ai_engine.forms import FormEngine, FormSession, load_template
from ai_engine.pipeline.demo import write_synthetic_wav
from ai_engine.pipeline.tts import KannadaTTSService, format_kannada_confirmation


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[idx], 3)


def evaluate_kannada_extraction() -> dict:
    cases_path = ROOT / "tests" / "fixtures" / "agricultural_loan_kannada.jsonl"
    cases = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    engine = FormEngine()

    exact_matches = 0
    valid_cases = 0
    rejection_cases = 0
    correct_rejections = 0
    latencies_ms: list[float] = []

    for case in cases:
        t0 = perf_counter()
        result = engine.extract(case["field"], kannada=case["kn"])
        latencies_ms.append((perf_counter() - t0) * 1000.0)
        if case["expected"]:
            valid_cases += 1
            if json.loads(result.model_dump_json())["values"] == case["expected"] and result.status == "needs_confirmation":
                exact_matches += 1
        else:
            rejection_cases += 1
            if result.status == "needs_correction" and not result.values:
                correct_rejections += 1

    return {
        "total_cases": len(cases),
        "valid_target_cases": valid_cases,
        "valid_exact_matches": exact_matches,
        "valid_accuracy": round(exact_matches / max(1, valid_cases), 4),
        "negative_cases": rejection_cases,
        "negative_correct_rejections": correct_rejections,
        "extraction_p50_ms": _percentile(latencies_ms, 50),
        "extraction_p95_ms": _percentile(latencies_ms, 95),
    }


def evaluate_translation_corpus_reference() -> dict:
    corpus_path = ROOT / "ai_engine" / "translation" / "data" / "fictional_form_answers.jsonl"
    rows = [json.loads(line) for line in corpus_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    engines = {
        key: FormEngine(load_template(ROOT / f"packages/contracts/forms/{key}.v1.schema.json"))
        for key in ("agricultural_loan", "bank_account", "agricultural_insurance")
    }
    form_map = {
        "agricultural_loan": "agricultural_loan",
        "bank": "bank_account",
        "insurance": "agricultural_insurance",
    }
    field_map = {
        "crop": "crop_type",
        "loan_amount": "requested_loan_amount",
        "survey_reference": "survey_number",
        "claim_amount": "insured_amount",
        "coverage_area": "land_area",
    }
    applicable = 0
    matched_with_kn = 0
    matched_with_en_ref = 0
    for row in rows:
        template_key = form_map.get(row.get("form", ""), "agricultural_loan")
        eng = engines[template_key]
        field_id = field_map.get(row["field"], row["field"])
        if field_id not in eng.template.properties:
            continue
        applicable += 1
        kn_res = eng.extract(field_id, kannada=row["kannada"])
        en_res = eng.extract(field_id, english=row["reference_english"])
        if kn_res.status == "needs_confirmation":
            matched_with_kn += 1
        if en_res.status == "needs_confirmation":
            matched_with_en_ref += 1
    return {
        "corpus_size": len(rows),
        "schema_mapped_entries": applicable,
        "direct_kannada_valid": matched_with_kn,
        "english_reference_valid": matched_with_en_ref,
    }


def evaluate_three_form_roundtrips() -> dict:
    fixtures = json.loads((ROOT / "fixtures" / "submissions.json").read_text(encoding="utf-8"))
    completed = []
    for sample in fixtures:
        template = load_template(ROOT / f"packages/contracts/forms/{sample['template_id']}.v1.schema.json")
        session = FormSession(FormEngine(template))
        for key in template.question_order:
            res = session.submit(english=str(sample["fields"][key]))
            assert res.status == "needs_confirmation"
            assert "ಸರಿಯೇ" in format_kannada_confirmation(key, res.values)
            session.confirm()
        assert session.draft().complete
        assert session.draft().confirmed == sample["fields"]
        completed.append(sample["template_id"])
    return {"completed_templates": completed, "all_passed": len(completed) == 3}


def evaluate_audio_guardrails() -> dict:
    import numpy as np
    import soundfile as sf

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        clean_wav = tmp_dir / "clean.wav"
        silent_wav = tmp_dir / "silent.wav"
        clipped_wav = tmp_dir / "clipped.wav"
        noisy_wav = tmp_dir / "noisy.wav"

        write_synthetic_wav(clean_wav, seconds=0.5)
        rate = 16_000
        samples = int(rate * 0.5)
        sf.write(silent_wav, np.zeros(samples, dtype=np.float32), rate, subtype="PCM_16")
        sf.write(clipped_wav, np.full(samples, 0.9999, dtype=np.float32), rate, subtype="PCM_16")
        rng = np.random.default_rng(42)
        sf.write(noisy_wav, np.clip(0.35 * rng.standard_normal(samples), -0.9, 0.9).astype(np.float32), rate, subtype="PCM_16")

        loaded = load_wav(clean_wav)
        rejected = {}
        for name, path in (("silence", silent_wav), ("clipping", clipped_wav), ("broadband_noise", noisy_wav)):
            try:
                load_wav(path)
                rejected[name] = False
            except SpeechRecognitionError:
                rejected[name] = True

    return {
        "clean_16khz_shape": list(loaded.shape),
        "rejected": rejected,
        "all_guardrails_passed": all(rejected.values()),
    }


def evaluate_mms_tts(repeats: int) -> dict:
    try:
        import resource
    except ImportError:
        resource = None

    with tempfile.TemporaryDirectory() as tmp:
        service = KannadaTTSService(backend="mms", cache_dir=Path(tmp))
        prompt = "ನಿಮ್ಮ ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎರಡೂವರೆ ಎಕರೆ. ಇದು ಸರಿಯೇ?"
        latencies: list[float] = []
        for _ in range(repeats):
            artifact = service.synthesize(prompt)
            latencies.append(artifact.latency_ms)
            artifact.path.unlink(missing_ok=True)
        peak_rss_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource else None

    return {
        "model": "facebook/mms-tts-kan",
        "cold_plus_first_ms": round(latencies[0], 3),
        "warm_runs_ms": [round(x, 3) for x in latencies[1:]],
        "warm_median_ms": round(statistics.median(latencies[1:]), 3) if len(latencies) > 1 else round(latencies[0], 3),
        "peak_rss_kib": peak_rss_kib,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Janavani AI rules, audio guardrails, and provisioned MMS TTS.")
    parser.add_argument("--include-mms", action="store_true", help="Run offline MMS TTS latency/memory benchmark.")
    parser.add_argument("--mms-repeats", type=int, default=4)
    args = parser.parse_args()

    report = {
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
        },
        "kannada_field_extraction": evaluate_kannada_extraction(),
        "fictional_corpus_50": evaluate_translation_corpus_reference(),
        "three_form_roundtrips": evaluate_three_form_roundtrips(),
        "audio_guardrails": evaluate_audio_guardrails(),
        "gated_models_status": {
            "indic_conformer_asr": "not_provisioned_locally (requires Hugging Face gated access)",
            "indic_trans2_translation": "not_provisioned_locally (requires Hugging Face gated access)",
        },
    }
    if args.include_mms:
        report["mms_tts_offline"] = evaluate_mms_tts(args.mms_repeats)

    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
