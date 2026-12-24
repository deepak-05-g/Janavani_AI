# Unified Janavani AI Pipeline

Central reusable orchestration layer combining local speech recognition (`ai_engine.asr`), Kannada-to-English translation (`ai_engine.translation`), schema-driven field extraction and validation (`ai_engine.forms`), and local Kannada read-back (`KannadaTTSService`).

## Pipeline data flow

1. `input_validation`: Validates input mode (`audio_path` XOR `kannada_text`), target `field_id` in the active form schema, and non-empty text.
2. `audio_preprocessing`: Reuses `ai_engine.asr.audio.load_wav` to validate WAV encoding/duration/energy, mix to mono, and resample to 16 kHz float32 (skipped for text inputs).
3. `kannada_transcription`: Uses `ModelLifecycleManager` + `SpeechRecognizer` to transcribe preprocessed waveforms into Kannada Unicode text (skipped for text inputs).
4. `english_translation`: Uses `ModelLifecycleManager` + `Translator` (IndicTrans2) to translate Kannada text to English (skipped only if `skip_translation=True`).
5. `field_extraction`: Uses `FormEngine.extract` against both Kannada and English inputs and compares extracted values.
6. `validation`: Verifies JSON Schema bounds/patterns/enums via `FieldRule.validation_error`, source comparison (`agree` vs `disagree`), and conflicts against previously confirmed fields.
7. `confirmation_request`: Produces Kannada and English confirmation or correction prompts without committing unconfirmed values.
8. The interactive assistant speaks the active Kannada question and reads back the validated normalized field value. It saves the value in its session only after an explicit typed confirmation or an exact, allowlisted Kannada yes/no ASR result. Unclear speech falls back to typed controls.

## Memory-saving inference modes

| Mode | ASR lifecycle | Translator lifecycle | Decoding & GC |
| --- | --- | --- | --- |
| `standard` | Kept loaded across turns | Kept loaded across turns | `num_beams=5`, `float32` |
| `balanced` | Unloaded before translation loads | Kept loaded across turns | `num_beams=3`, `float32`, stage GC |
| `low_memory` | Unloaded after ASR stage | Unloaded after translation stage | `num_beams=1`, `float32`, stage GC |

Override individual settings with `MemoryConfig.from_mode(...)` or CLI flags (`--num-beams`, `--dtype`).

## Terminal commands

Run from the repository root in the activated WSL ASR/translation Python environment:

```bash
# Single field from Kannada text
python -m ai_engine.pipeline run --field land_area --text "ಎರಡೂವರೆ ಎಕರೆ"

# Single field from Kannada WAV audio (JSON output)
python -m ai_engine.pipeline run --field land_area --audio fixtures/kannada_audio/agri-02.wav --json

# Interactive agricultural loan assistant (sequential schema prompts + JSON export)
python -m ai_engine.pipeline assist --output artifacts/applications/fictional_loan.json

# Interactive local Kannada speech prompts and read-backs
python -m ai_engine.pipeline assist --play-audio --tts-backend indic-tts \
  --output artifacts/applications/fictional_loan.json

# Explicit offline eSpeak NG alternative (install and verify its Kannada voice first)
python -m ai_engine.pipeline assist --play-audio --tts-backend espeak-ng

# End-to-end demonstration (real models when provisioned, or explicit --simulate)
python -m ai_engine.pipeline demo --simulate
```

`--simulate` uses explicitly labeled fixture-backed ASR and translation doubles (`inference_mode="simulated_demo"`) while still running real WAV preprocessing and real `FormEngine`/`FormSession` schema validation. Real pipeline calls without `--simulate` fail visibly at the missing stage (`kannada_transcription` or `english_translation`) if gated checkpoints have not been downloaded and reviewed.

## Kannada TTS backends and model setup

The CLI defaults to [MMS Kannada](../tts/README.md) for `assist --play-audio`. Provision with `python -m ai_engine.tts download-mms`. Only question prompts are cached. The interactive real workflow uses direct extraction for structured fields and names, reserving translation for free text. The lower-level `run` command still compares both paths unless given `--skip-translation`.

The optional `indic-tts` backend reads local FastPitch and HiFi-GAN checkpoints. The official Indic-TTS repository lists Kannada (`kn`) and publishes the `kn.zip` checkpoint archive (about 1.41 GB) in its [v1 checkpoint release](https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release). Extract its `kn` directory to `artifacts/models/indic-tts/kn/` (ignored by Git). It should contain the following files.

```text
kn/
  fastpitch/best_model.pth
  fastpitch/config.json
  fastpitch/speakers.pth
  hifigan/best_model.pth
  hifigan/config.json
```

Set `JANAVANI_TTS_MODEL_DIR` or pass `--tts-model-dir` to use another local directory. The source repository is MIT-licensed ([LICENSE.txt](https://github.com/AI4Bharat/Indic-TTS/blob/master/LICENSE.txt)); the release page does not state a separate checkpoint license. Confirm checkpoint usage and redistribution terms before bundling or distributing weights.

The official [inference setup](https://github.com/AI4Bharat/Indic-TTS/tree/master/inference) specifies Python 3.9+, Linux packages `libsndfile1-dev`, `ffmpeg`, and `enchant`, plus `inference/requirements-ml.txt` and `inference/requirements-utils.txt`. Its full repository setup also uses the AI4Bharat TTS fork and unpinned training/inference dependencies. `requirements-ml.txt` pins `numba==0.56.2`; the upstream Numba 0.56.2 setup explicitly excludes Python 3.11 and later. Use an isolated Python 3.10 environment for the documented dependency set rather than changing the project's ASR environment. Review and pin the exact AI4Bharat TTS source revision and resolved dependencies before executing/installing custom model code. The adapter's `Synthesizer` call follows the official sample's local FastPitch/HiFi-GAN configuration; this project has not yet validated the real Kannada checkpoint or the whole upstream normalization/post-processing pipeline.

After reviewing and pinning the upstream TTS fork, the documented WSL setup is:

```bash
sudo apt-get install libsndfile1-dev ffmpeg enchant
python3.10 -m venv "$HOME/.cache/janavani-ai/tts-venv"
source "$HOME/.cache/janavani-ai/tts-venv/bin/activate"
git clone https://github.com/AI4Bharat/Indic-TTS "$HOME/.cache/janavani-ai/Indic-TTS"
cd "$HOME/.cache/janavani-ai/Indic-TTS"
git checkout <reviewed-indic-tts-commit>
git clone https://github.com/gokulkarthik/TTS "$HOME/.cache/janavani-ai/upstream-tts"
cd "$HOME/.cache/janavani-ai/upstream-tts"
git checkout <reviewed-tts-fork-commit>
pip install -e '.[all]'
cd "$HOME/.cache/janavani-ai/Indic-TTS/inference"
pip install -r requirements-ml.txt -r requirements-utils.txt
```

Download and verify the official Kannada archive separately, then extract it so `kn/fastpitch/...` and `kn/hifigan/...` are directly under `JANAVANI_TTS_MODEL_DIR`:

```bash
mkdir -p "$HOME/.cache/janavani-ai/models/indic-tts"
curl -L 'https://github.com/AI4Bharat/Indic-TTS/releases/download/v1-checkpoints-release/kn.zip' \
  -o "$HOME/.cache/janavani-ai/kn.zip"
sha256sum "$HOME/.cache/janavani-ai/kn.zip"
unzip "$HOME/.cache/janavani-ai/kn.zip" -d "$HOME/.cache/janavani-ai/models/indic-tts"
export JANAVANI_TTS_MODEL_DIR="$HOME/.cache/janavani-ai/models/indic-tts/kn"
```

The upstream release page does not publish an expected archive checksum; record the locally observed SHA-256 for reproducibility, not as an upstream-verified checksum.

`--tts-backend espeak-ng` selects a distinct offline alternative; it is never selected automatically. eSpeak NG's published language table lists Kannada (`kn`), but confirm the installed build with `espeak-ng --voices=kn`. It is licensed under GPL-3.0; observe its distribution terms. Speech quality and the installed build are not validated on this machine, so have a Kannada speaker review its output before relying on it for important fields.

For model-free operation, the assistant can play prerecorded field questions from `fixtures/kannada_audio/questions/<field_id>.wav` when Indic-TTS is unavailable. No recordings are included by default; only add approved Kannada recordings. Dynamic read-backs cannot use a prerecorded substitute: if local synthesis is unavailable, the Kannada text remains visible and the assistant requires manual confirmation. Reusable question WAVs are cached under ignored `artifacts/tts-cache/`; dynamic read-back WAVs are temporary and deleted after playback so names, amounts, and identifiers are not left in the cache. `--play-audio` uses local SoundDevice/SoundFile playback; install the pinned optional playback dependency with `python -m pip install -r ai_engine/asr/requirements-record.txt`. No backend has a cloud fallback.

Spoken confirmation is opt-in at the prompt with `audio:<confirmation.wav>`. Exact phrases such as `ಹೌದು`, `ಸರಿ`, `ಇಲ್ಲ`, and `ಸರಿಯಿಲ್ಲ` are accepted; uncertain, mixed, or unavailable ASR results require typed `y`, `r`, or `c`. `repeat` repeats the active question, and `p` repeats the current normalized read-back. A rejected or corrected proposal is never committed until explicit confirmation.

Run unit tests with `python -m pytest -q tests/test_tts.py tests/test_pipeline.py`. Once the model code and checkpoints are reviewed and provisioned, run the no-network integration test with `JANAVANI_RUN_REAL_TTS=1 python -m pytest -q tests/test_tts_integration.py`.
