# Kannada text-to-speech

Local offline Kannada speech synthesis for form questions and normalized value confirmation read-back.

## Model evaluation and license verification

| Model | License | Artifacts & runtime | Compatibility with current workspace |
| --- | --- | --- | --- |
| [AI4Bharat Indic-TTS](https://github.com/AI4Bharat/Indic-TTS) (`v1-checkpoints-release/kn.zip`) | **MIT License** (`LICENSE.txt`, IIT-M SMT Lab training data) | FastPitch + HiFi-GAN V1 (`male`, `female` speakers, 22,050 Hz, 1.41 GiB archive). Requires `gokulkarthik/Trainer`, `gokulkarthik/TTS`, `numba==0.56.2`, `protobuf==3.20`, `ai4bharat-transliteration`, `pyenchant`, `ffmpeg`, `libsndfile1-dev`, and `enchant`. | **Incompatible with the active Python 3.11 / NumPy 2.4 / ONNX environment**: `uv pip install --dry-run` fails with an unsatisfiable conflict (`TTS==0.22.0` requires `numba>=0.57.0` vs pinned `numba==0.56.2`), `protobuf==3.20` conflicts with `onnx==1.20.1` (`protobuf==7.36.2`), `ai4bharat-transliteration` pulls `indic-nlp-library==0.92` colliding with `indic-nlp-library-itt==0.1.1`, Ubuntu WSL lacks `enchant` and `ffmpeg`, and Windows Python 3.13.7 is outside `TTS <3.12`. Supported only via the optional `backend="indic_tts"` adapter in a separate legacy Python 3.9/3.10 environment. |
| [Meta MMS-TTS Kannada](https://huggingface.co/facebook/mms-tts-kan) (`facebook/mms-tts-kan`) | **CC-BY-NC 4.0** (academic/non-commercial portfolio use; retain citation & license notice) | VITS (`model.safetensors`, ~138.5 MiB, 16,000 Hz, pinned revision `30e3c5d533e8c559c10bf0d25637fea51b95bd7c`, public / non-gated). | **Verified offline-compatible default (`backend="mms"`)**: uses `transformers.VitsModel` + `AutoTokenizer` + `safetensors` + `soundfile` already installed in `~/.cache/janavani-ai/asr-venv` with zero extra dependencies and zero custom remote Python code. |

## Offline setup

From the repository root in the activated WSL `asr-venv`:

```bash
python -m ai_engine.tts download-mms
python -m ai_engine.tts verify
python -m ai_engine.tts cache-questions
```

After `download-mms`, synthesis runs offline (`local_files_only=True`, `HF_HUB_OFFLINE=1`) without cloud APIs.

## Usage

```bash
# Synthesize a Kannada sentence to WAV and measure latency
python -m ai_engine.tts speak "ನಿಮ್ಮ ಜಮೀನು ಎರಡೂವರೆ ಎಕರೆ. ಇದು ಸರಿಯೇ?" --output artifacts/confirm.wav --play

# Use prerecorded question WAVs as a lightweight fallback before or when TTS is unavailable
python -m ai_engine.tts speak "ಅರ್ಜಿದಾರರ ಪೂರ್ಣ ಹೆಸರು ಏನು?" --question-id applicant_name \
  --prerecorded-dir fixtures/kannada_audio/questions --fallback-policy prerecorded_first
```

Note on `facebook/mms-tts-kan`: its `vocab.json` covers Kannada letters/marks (`ಅ`-`್`) and digits (`0`-`9`) without Latin letters. `ai_engine.tts.normalizer` and `ai_engine.tts.messages` automatically convert normalized numbers (`2.5` -> `ಎರಡೂವರೆ`), survey IDs (`007/02A`), currency (`₹`), schema aliases (`acres` -> `ಎಕರೆ`, `Paddy` -> `ಭತ್ತ`), and Latin spellings into speakable Kannada words before synthesis.
