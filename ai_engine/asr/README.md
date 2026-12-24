# Kannada speech recognition

Run a short local WAV through AI4Bharat IndicConformer and send the Kannada transcript to the existing IndicTrans2 translator. The audio loader reads PCM or floating-point WAV, mixes stereo to mono, and resamples to 16 kHz. It checks the file before model loading and rejects empty, near-silent, unreadable, unsupported, or over-30-second clips. The silence check measures signal energy. The recognizer returns the model's Unicode text with surrounding whitespace removed.

## Model and decoder

| Official checkpoint | Audio and inference | Trade-off |
| --- | --- | --- |
| [IndicConformer 600M multilingual](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) | The published API loads a custom Transformers `AutoModel` wrapper and calls it with a float waveform shaped `(1, samples)`, a two-letter language code, and `ctc` or `rnnt`. This module calls `model(waveform, "kn", "ctc")` for one 16 kHz answer. | Covers Kannada and 21 other languages. The pinned repo's assets total about 2.56 GB as listed by Hugging Face. The CTC path is the desktop baseline. |
| [Kannada-specific IndicConformer](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large) | The model card describes a 120M-parameter encoder with CTC and RNN-T decoders. It uses the AI4Bharat NeMo fork and `language_id="kn"` for Kannada. | The published `.nemo` checkpoint is 523 MB and specializes in Kannada. It would need a separate NeMo environment and adapter. Compare recognition quality and runtime on the same recordings before choosing it. [Checkpoint file listing](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large/tree/main) |

The published multilingual setup lists Transformers, TorchAudio, ONNX 1.20.1, and ONNX Runtime 1.20.1. This CPU setup uses the CPU ONNX Runtime package and matching PyTorch and TorchAudio wheels. SoundFile decodes WAV without requiring an FFmpeg or TorchCodec installation. [Official model setup](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual#installation) · [SoundFile installation](https://pypi.org/project/soundfile/0.13.1/)

## Set up and download in Ubuntu WSL 2

Open the repository root inside Ubuntu. If needed, add the project-local uv installation to your PATH with `export PATH="$HOME/.cache/janavani-ai/bin:$PATH"`. Use a separate environment so the earlier translation environment stays usable.

```bash
export UV_PYTHON_INSTALL_DIR="$HOME/.cache/janavani-ai/python"
export UV_CACHE_DIR="$HOME/.cache/janavani-ai/uv-cache"
uv venv --python 3.11 "$HOME/.cache/janavani-ai/asr-venv"
source "$HOME/.cache/janavani-ai/asr-venv/bin/activate"
uv pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.9.1' 'torchaudio==2.9.1'
uv pip install -r ai_engine/asr/requirements.txt -r ai_engine/translation/requirements-test.txt
```

1. Sign in on the multilingual model page and accept its access conditions. Run `hf auth login` yourself and enter a read-only token in the interactive prompt. The download step uses Hugging Face. Recognition uses local files and keeps your audio local. [Hugging Face gated model guide](https://huggingface.co/docs/hub/en/models-gated)
2. Download the full pinned snapshot into the dedicated Hub cache. Keep the same `HF_HUB_CACHE` for setup and recognition.

   ```bash
   export HF_HUB_CACHE="$HOME/.cache/janavani-ai/asr-hub"
   hf download ai4bharat/indic-conformer-600m-multilingual --revision 2a77d305038dfc502fd9464e7d028b90381976cb
   ```

3. The download command prints the local snapshot path. Open `config.json` and the three `model_*.py` files as text. Inspect the `auto_map` entry and trace imports, model initialization, asset lookups, preprocessing, and decoding. Inspect the TorchScript preprocessor archive at `assets/preprocessor.ts` as data. Confirm it is the official artifact before executing it. After the review, save the checksums.

   ```bash
   python -m ai_engine.asr record-review --confirm-reviewed
   ```

   The record covers the Python files, configuration, and TorchScript. Recognition checks the record and uses the exact revision with Hugging Face offline mode. The review command also sets the dedicated cache's local `main` reference to that revision if the reference is missing. This supports asset lookups that use the default revision. [Hugging Face cache layout](https://huggingface.co/docs/huggingface_hub/en/guides/manage-cache)
4. For English output, provision the [separate IndicTrans2 checkpoint](../translation/README.md) and set the same `JANAVANI_MODEL_DIR` you used for translation. You can also pass the exact translation checkpoint folder with `--translation-model-dir`.

## Record a fictional answer

On Windows, run these PowerShell commands from the repository root. The optional recorder uses your default input device and writes a local mono PCM WAV. Its dependencies are independent of the speech models. [SoundDevice installation](https://python-sounddevice.readthedocs.io/en/latest/installation.html)

```powershell
py -3.13 -m venv .venv/asr-recorder
.\.venv\asr-recorder\Scripts\python.exe -m pip install -r ai_engine/asr/requirements-record.txt
.\.venv\asr-recorder\Scripts\python.exe -m ai_engine.asr.record fixtures/kannada_audio/agri-02.wav --seconds 5
```

When prompted, say **ನನ್ನ ಬಳಿ ಎರಡು ಎಕರೆ ಜಮೀನು ಇದೆ**. Use a quiet room and keep the recording to one answer. You can also export a PCM WAV from an audio editor. Keep recordings of fictional answers in the [sample folder](../../fixtures/kannada_audio/README.md). Use your own voice or recordings made with consent. Git ignores the audio files in that folder.

## Run on a WAV file

From the activated Ubuntu environment, run:

```bash
python -m ai_engine.asr transcribe fixtures/kannada_audio/agri-02.wav
python -m ai_engine.asr transcribe fixtures/kannada_audio/agri-02.wav --asr-only
```

The first command displays the original Kannada transcription, English translation, and separate timings. Transcription timing covers WAV processing, model loading, and decoding. Translation timing covers the translator call, including its first model load. If translation fails, the CLI still shows the Kannada transcript. The second command runs just the Kannada stage. Compare the text on screen with what you said.

In Python, create one `SpeechRecognizer` and call `transcribe(path)` for each short WAV. Reusing the instance avoids reloading IndicConformer. If your program imports Hugging Face before loading the recognizer, launch it with `HF_HUB_CACHE` and `HF_HUB_OFFLINE=1` already set.

## Tests

```bash
python -m pytest -q tests
JANAVANI_ASR_TEST_WAV=fixtures/kannada_audio/agri-02.wav python -m pytest -q tests/test_asr_integration.py
JANAVANI_ASR_TEST_WAV=fixtures/kannada_audio/agri-02.wav JANAVANI_RUN_VOICE_TRANSLATION=1 \
  python -m pytest -q tests/test_asr_integration.py
```

Unit tests use synthetic WAV signals for preprocessing and test doubles for model and microphone calls. The opt-in integration tests need a real fictional WAV and reviewed local checkpoints. They block Python socket connections while invoking the models.
