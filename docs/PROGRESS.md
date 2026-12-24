# Project progress

## 2026-12-24 · Integration follow-up

The checkout resumed at published `bb3e87a`. GitHub Actions run 51623326391 failed on missing CPU audio dependencies and an obsolete Android SDK package. Installed dependencies are now explicit in CI. Demo credentials that had been published as defaults have been retired. The loopback Compose stack uses fresh local settings and a separate volume to preserve prior data. Tests now isolate each PostgreSQL run in its own schema instead of truncating configured tables. Reviewer details use the server record UUID and separate audit events even when two submitters use the same submission UUID.

| Check | Result |
| --- | --- |
| Ubuntu WSL 2, Python 3.11.18, `HF_HUB_OFFLINE=1 JANAVANI_RUN_MMS=1 python -m pytest -q -rs tests` | 232 passed, 5 gated/optional skips. |
| `HF_HUB_OFFLINE=1 python ml/evaluate.py --include-mms` | 66/66 valid fixture matches, 29/29 invalid rejections, three template round trips, synthetic noise/silence/clipping rejected. On i5-13500HX with the pinned MMS model below, same 2.5-acre prompt, 7,012.198 ms cold, 1,807.826 ms median of three warm calls, process peak 677,636 KiB. No human listening score. |
| Windows, Docker Desktop, PostgreSQL 17, Python 3.13, `python infra/local.py up`, `python infra/local.py examples` twice and `python infra/local.py test` | Healthy stack. Three accepted and three replays. Six API tests passed including concurrent idempotency, discarded acknowledgment, separate submitters, decimal increments, redacted errors and strict final confirmation. Starlette warned about future deprecation of httpx for TestClient. |
| Windows Node 22.18, `npm.cmd test`, `npm.cmd run build`, `npm.cmd audit --omit=dev` in apps/admin | Three component tests passed using mocked API responses, production build passed, npm reported zero production dependency vulnerabilities. |

## 2026-12-24 · Phases 3–8, full-stack integration, Android app, API, dashboard, CI, and evaluation

### Completed

- **Android application (`apps/android/`)**: Built the full Jetpack Compose + Kotlin application supporting all three v1 schemas (`agricultural_loan`, `bank_account`, `agricultural_insurance`) with bilingual English/Kannada UI toggle, online/offline network indicator, microphone permission flow, Android on-device `SpeechRecognizer` (`kn-IN`) & `TextToSpeech` hooks, ICU Kannada→Latin transliteration, ML Kit Kannada→English adapter, explicitly labeled `[Simulated Speech Samples]` and typed fallbacks, Kannada read-back confirmation (`ನೀವು ಹೇಳಿದ್ದು ... ಇದು ಸರಿಯೇ?`), draft persistence across restarts, SQLCipher 4.9 + `AndroidKeyStore` AES-GCM key wrapping, `allowBackup="false"` + `data_extraction_rules.xml`, atomic snapshot+outbox confirmation, and WorkManager `Sync`/`Reconcile` workers with idempotency keys and receipt cleanup.
- **Backend API & PostgreSQL (`services/api/`)**: Implemented FastAPI service with SQLAlchemy 2.0, Alembic migration (`0001_initial_schema`), RBAC auth (`submitter`, `reviewer`, `admin`) using PBKDF2-SHA256 + HMAC-SHA256 bearer tokens, `GET /health` & `GET /v1/health`, `GET /v1/forms`, `POST /v1/submissions` with PostgreSQL `ON CONFLICT DO NOTHING` transactional deduplication (`uq_submitter_submission_id`) and canonical SHA-256 conflict detection (`409`), masked reviewer views (`••••2A` on `survey_number`), review status updates (`POST /v1/submissions/{id}/review`), and audit event history without raw sensitive values.
- **Admin Dashboard (`apps/admin/`)**: Built React 19 + TypeScript + Vite 6 + Tailwind CSS 4 reviewer portal connected directly to FastAPI, including sign-in, summary stats, search/template/status/flagged filtering, pagination, submission detail with masked identifiers and review flags, approval/correction/rejection workflow, print/PDF view, loading/error/empty states, and audit timeline.
- **Evaluation, infrastructure, CI, and docs**: Added [ml/evaluate.py](../ml/evaluate.py), [infra/docker-compose.yml](../infra/docker-compose.yml), [services/api/Dockerfile](../services/api/Dockerfile), [apps/admin/Dockerfile](../apps/admin/Dockerfile), [.github/workflows/ci.yml](../.github/workflows/ci.yml), [docs/WALKTHROUGH.md](WALKTHROUGH.md), updated [README.md](../README.md), and captured actual screenshots in [docs/screenshots/](screenshots/).

### Measured checks

- **WSL AI suite (`HF_HUB_OFFLINE=1 JANAVANI_RUN_MMS=1`)**: `python -m pytest -q -rs tests` returned **232 passed, 5 skipped** (opt-in gated ASR/translation/Indic-TTS checks).
- **WSL offline evaluation (`ml/evaluate.py --include-mms`)**:
  - Kannada extraction fixture suite (95 cases): **66/66** valid exact matches (100%), **29/29** negative rejections; extraction latency p50 `0.056 ms`, p95 `0.688 ms`.
  - Three complete form round trips (`agricultural_loan`, `bank_account`, `agricultural_insurance`): **all passed**.
  - Synthetic audio guardrails (silence, clipping, broadband noise rejection): **all passed**.
  - Offline MMS-TTS (`facebook/mms-tts-kan`, CPU): cold+first `4,591.593 ms`, warm runs `[1459.856, 1374.483, 1288.272]` ms (median `1,374.483 ms`), peak RSS `659,220 KiB`.
- **Android JVM & emulator instrumentation (`janavani-api31`, Android 12 x86_64)**:
  - `./gradlew :app:testDebugUnitTest :app:assembleDebug` passed **6/6** JVM unit tests (`FormsTest` 3, `SyncTest` 3) and built `app-debug.apk`.
  - `./gradlew :app:connectedDebugAndroidTest` passed **9/9** instrumentation tests (`FormWorkflowUiTest` 3 covering all 3 schemas plus edit + restart draft recovery; `StorageAndSyncInstrumentationTest` 6 covering SQLCipher wrong passphrase/plain SQLite rejection, Keystore key-loss error, mid-transaction rollback, vault close persistence, backup exclusion, and WorkManager 503/401/409/200 receipt cleanup).
- **FastAPI + PostgreSQL 17 (`services/api/`)**: `alembic upgrade head` and `pytest -v tests` passed **4/4** integration tests on PostgreSQL (including 10 concurrent identical idempotent uploads + 409 conflict replay, RBAC, masking, search/pagination, and audit safety).
- **Admin Dashboard (`apps/admin/`)**: `npm.cmd test` passed **3/3** Vitest tests; `npm.cmd run build` produced `dist/`; Docker Compose (`postgres`, `api`, `admin`) started healthy and passed headless Chrome verification against live API data.

### Remaining blockers and limitations

- Gated Hugging Face AI4Bharat checkpoints (`ai4bharat/indic-conformer-600m-multilingual`, `ai4bharat/indictrans2-indic-en-dist-200M`) are not locally provisioned; real ASR WER, real translation accuracy, CTranslate2 FP32/INT8 comparisons, and physical 2 GB ARM64 phone memory/latency budgets remain unverified until gated access and target hardware are provided.

## 2026-12-24 · Phase 2, contracts

Added bank account and agricultural insurance schemas alongside the loan schema, fictional payloads, field confirmation rules, direct address transliteration, date validation and read-back. The [contract guide](../packages/contracts/README.md) lists consumers. WSL Python 3.11.18, `python -m pytest -q tests/test_templates.py tests/test_forms.py tests/test_pipeline.py tests/test_tts.py` returned **185 passed** including three complete fixture round trips. Spoken quality remains unverified.

## 2026-12-24 · Phase 1, desktop

Connected real MMS synthesis to the interactive CLI, with uncached temporary read-backs. Structured interactive answers bypass neural translation. Added clipping and stationary broadband noise rejection with synthetic signal tests.

- WSL Ubuntu, Python 3.11.18, i5-13500HX CPU, `HF_HUB_OFFLINE=1 JANAVANI_RUN_MMS=1 python -m pytest -q -s tests/test_tts_integration.py` passed MMS and skipped legacy Indic-TTS. With Python socket connects blocked, three uncached calls on the same fictional 2.5-acre confirmation produced non-empty 16 kHz WAVs. Wall times were 12,925.561 ms including cold load, then 1,723.059 and 1,553.786 ms. Peak pytest process RSS via getrusage was 646,508 KiB. Model [facebook/mms-tts-kan](https://huggingface.co/facebook/mms-tts-kan) revision `30e3c5d533e8c559c10bf0d25637fea51b95bd7c`, CC BY-NC 4.0.
- Same environment, `JANAVANI_RUN_MMS=1 python -m pytest -q -rs tests` returned **224 passed and 5 skipped**. Gated ASR and translation, complete voice pipeline, approved recordings, human speech review and legacy Indic-TTS still pending. No real WER or spoken-confirmation rate measured.
- Windows project-local SDK 35 and Gradle 8.14.3 installed. `adb devices` showed no handset. GitHub now reports write permission.

## 2026-12-24 · Baseline audit

Read the brief with `pdftotext -layout ep-2.pdf -`, inspected source, dependency pins, tests and contracts, then ran `git status -sb`, `git branch -avv`, `git log --all`, `git remote add origin https://github.com/deepak-05-g/Janavani_AI.git`, `git fetch origin` and `git ls-remote origin`. Both histories were empty. See [audit and acceptance plan](AUDIT.md).

Ubuntu WSL 2, Python 3.11 in `~/.cache/janavani-ai/asr-venv`, `python -m pytest -q -rs tests` returned **221 passed, 5 skipped**. All skips are opt-in model or recording checks. Both pinned AI4Bharat configs returned 401 on HEAD. Windows has Python 3.13, Node 22.18.0, Java 24 and a running Docker engine 29.5.3. GitHub CLI reported read access only.

## Offline Android AI feasibility and TTS proof of concept

### Completed

- Created [the mobile feasibility report](MOBILE_AI_FEASIBILITY.md) and an isolated source-only [Android ONNX TTS sample](../apps/android/mobile-ai-poc/). The sample uses the Java ONNX Runtime API, ARM64 ABI filter, local assets, code-point tokenization, CPU inference off the UI thread, and PCM playback. It is not connected to the production app or form workflow.
- Added `ai_engine.tts.export_onnx` and `ai_engine.tts.benchmark_onnx`. The exporter verifies only the pinned local `facebook/mms-tts-kan` Safetensors snapshot, exports opset-17 ONNX with dynamic input/output sequence dimensions, validates the graph, and runs three input-length checks with local ONNX Runtime CPU. The benchmark reports session load, per-input median latency, and process peak RSS.
- Verified from official sources that the Kannada-only IndicConformer is 120M parameters with a 523,192,320-byte `.nemo` checkpoint and CTC/RNNT decoding; the current multilingual ASR assets are about 2.56 GB. IndicTrans2 is a custom model type; its upstream repo defines an `IndicTransOnnxConfig` and supplies Fairseq/CT2 variants. The official CTranslate2 architecture list does not list the custom HF model directly. No conversion was attempted without local reviewed weights.
- Inspected ONNX Runtime Android 1.22.0 AAR native contents for `arm64-v8a`, `armeabi-v7a`, `x86`, and `x86_64`. This verifies the package's published ABI contents only; no Android app build or model execution was possible.
- Confirmed the Android sample's Kannada character-tokenization for its 69-token string matches the pinned Hugging Face tokenizer exactly.
- Reproduced desktop inference for the pinned TTS model. Environment: Ubuntu 26.04 in WSL 2, Intel Core i5-13500HX, 20 logical CPUs, 7.6 GiB visible WSL RAM, Python 3.11.18, PyTorch 2.9.1+cpu, Transformers 4.57.6, ONNX 1.20.1, ONNX Runtime 1.20.1.

### Measured evidence

| Method | Result |
| --- | --- |
| Local MMS source checkpoint | `model.safetensors` 145,255,928 bytes (138.5 MiB); model card reports 36.3M parameters and CC-BY-NC 4.0. |
| Desktop PyTorch MMS TTS (prior five-run single-sentence check) | Load 5,167.26 ms; synthesis 1,020.529, 710.921, 679.788, 725.616, and 674.739 ms (median 710.921 ms); process peak RSS 599.72 MiB. Output 16 kHz. |
| Reproducible ONNX export command | `python -m ai_engine.tts.export_onnx --output ~/.cache/janavani-ai/mobile-poc/mms-vits-export-final-check.onnx` completed. It produced 114,470,344 bytes (109.1 MiB), opset 17; export took 4,845.697 ms. Export + PyTorch + ORT verification process peak RSS was 2,152.50 MiB, which is not an inference-only measure. Legacy TorchScript exporter emitted tracer warnings for model control flow/shape checks. The graph is 21.2% smaller than the Safetensors file due to export/graph pruning, not quantization. |
| Dedicated ONNX CPU benchmark, five calls per input | ORT session load 775.137 ms; median 90.911 ms (9 tokens), 600.079 ms (69), 786.442 ms (107); process peak RSS 633.53 MiB. Sample counts and exact calls are in the feasibility report's methodology. The generated sample count varied because VITS duration is stochastic. |
| Previous dynamic ONNX INT8 experiment | A separate 114,332,842-byte graph became 112,196,155 bytes (~1.9% smaller). Quality and comparable inference latency were not measured; this result does not apply to the current export byte-for-byte. |
| Desktop IndicTrans2 / ASR | Blocked: required local checkpoints are missing. The translation benchmark's missing-file check failed visibly; no actual translation, ASR, CT2, peak memory, or INT8 result is claimed. |

### Checks

| Command or method | Result |
| --- | --- |
| `~/.cache/janavani-ai/asr-venv/bin/python -m pytest -q -rs tests` (Ubuntu WSL 2, Python 3.11.18) | **221 passed, 5 skipped**. All skips require optional real ASR, translation, unified-pipeline, or TTS model/audio assets. |
| `python -m compileall -q ai_engine tests`; `python -m ai_engine.tts.export_onnx --help`; `python -m ai_engine.tts.benchmark_onnx --help` | Passed in the same WSL environment. |
| `python -m ai_engine.tts.export_onnx --output ~/.cache/janavani-ai/mobile-poc/mms-vits-export-final-check.onnx` | Passed offline using the pinned local checkpoint; produced a dynamic ONNX graph and report, then tested 9-, 69-, and 107-token input. |
| `python -m ai_engine.tts.benchmark_onnx --model ~/.cache/janavani-ai/mobile-poc/mms-vits-export-script-test.onnx --repeats 5` | Passed with CPUExecutionProvider; timings and RSS are recorded above. |
| Compared the Android sample's `SAMPLE_TEXT` token IDs with the pinned Hugging Face tokenizer | Passed: all code points are supported and the generated 69 token IDs match. This does not execute Java or Android inference. |
| Android tool probe (`gradle`, `adb`, `sdkmanager`) | Unavailable. No Gradle build, emulator run, or device test was possible. |

### Blockers and status

- Windows environment has Java but no Android SDK, Gradle, ADB, or emulator; no physical Android handset is attached. The Android source has not been compiled or run. The ONNX AAR check is not model compatibility proof.
- The 2 GB Android target remains unverified. The published Kannada `.nemo` weight file plus the candidate ONNX TTS graph already total roughly 608 MiB on disk, before translation, application/runtime, or temporary copies. These are artifacts/file-size arithmetic, not an Android deployment.
- **Android components ready for production integration: none.** The desktop TTS ONNX file and source sample are candidates for the next physical-device test only. Do not claim complete offline phone AI until ASR, translation, and TTS all run end-to-end in airplane mode on the target device.
- Preserve typed/manual confirmation, prerecorded prompts, and no-cloud behavior as the fallback. Model-specific commercial license limitations and speaker quality review remain unresolved.

## Local Kannada TTS and spoken confirmation

### Completed

- Added reusable [KannadaTTSService](../ai_engine/pipeline/tts.py) with local AI4Bharat Indic-TTS FastPitch/HiFi-GAN loading, Kannada WAV output, model-aware content-addressed caching for reusable questions only, playback helpers, measurable synthesis/cache latency, and an explicitly selected eSpeak NG backend. Dynamic read-back WAVs are temporary and deleted after playback to avoid caching identifying field values. No backend downloads or sends text to a cloud service.
- Added Kannada read-back built from normalized, validated field values. It speaks numbers/units in Kannada words, maps supported crop/purpose/district values, and spells survey identifiers digit-by-digit to preserve leading zeroes. The sample `2.5 acres` produces `ನಿಮ್ಮ ಜಮೀನಿನ ವಿಸ್ತೀರ್ಣ ಎರಡೂವರೆ ಎಕರೆ. ಇದು ಸರಿಯೇ?`.
- Integrated question playback/repeat and normalized read-back into the existing CLI assistant. Reusable questions can fall back to `fixtures/kannada_audio/questions/<field_id>.wav`; generated audio is stored under ignored `artifacts/tts-cache/`.
- Added exact-phrase Kannada yes/no/correction recognition through the existing offline ASR model. Mixed or uncertain results and unavailable ASR require manual controls. Proposals remain pending until an explicit `y` or unambiguous spoken affirmative; rejection/correction does not commit.
- Verified against official [Indic-TTS repository](https://github.com/AI4Bharat/Indic-TTS), [inference guide](https://github.com/AI4Bharat/Indic-TTS/tree/master/inference), and [v1 checkpoint release](https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release): Kannada (`kn`) is listed, the release offers `kn.zip` (~1.41 GB), inference uses FastPitch + HiFi-GAN, and the repository code is MIT. The release page does not specify a separate checkpoint license; do not redistribute model weights until those terms are confirmed.
- The official inference requirements are not a compatible install recipe for the existing Python 3.11 AI environment: `inference/requirements-ml.txt` pins `numba==0.56.2`, whose official setup permits Python `<3.11`. The upstream setup also uses unpinned dependencies and a custom TTS fork. Documented a separate reviewed Python 3.10 install path rather than altering the ASR environment.
- Evaluated [eSpeak NG](https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md) as an offline-compatible alternative: its published language table lists Kannada (`kn`), but it was not installed on this machine. It is an explicit backend (GPL-3.0), never an automatic switch; runtime voice availability and pronunciation quality need validation. Prerecorded questions and manual confirmation remain the lightweight fallbacks.

### Checks

| Command or method | Result |
| --- | --- |
| `~/.cache/janavani-ai/asr-venv/bin/python -m pytest -q -rs tests` in Ubuntu WSL 2 (`Python 3.11.18`) | **221 passed, 5 skipped**. Skips are opt-in real ASR, translation, unified pipeline, and TTS integrations requiring reviewed checkpoints/audio. |
| `python -m pytest -q tests/test_tts.py tests/test_tts_integration.py tests/test_pipeline.py` in the same WSL environment | **29 passed, 1 skipped** (the opt-in real TTS test). Covers mocked inference/cache, ephemeral read-back cleanup, valid WAV playback dispatch, missing-model/prerecorded fallback, explicit eSpeak backend behavior, normalized-value read-back, repeat/correction, allowlisted speech yes/no, and manual fallback. |
| `python -m compileall -q ai_engine tests` and `python -m ai_engine.pipeline assist --help` | Passed. CLI exposes opt-in playback, local backend, model/cache/question-audio paths, and speaker selection. |
| CLI `assist --simulate --play-audio --tts-model-dir /tmp/janavani-missing-tts` with `quit` input | Exited 1 on user abort as expected. Displayed the Kannada question, reported unavailable local audio clearly, offered manual controls, and did not export a form. |
| `command -v espeak-ng`, `type -a espeak-ng`, and `espeak-ng --voices=kn` in WSL; `Get-Command espeak-ng` in Windows | Not installed on either checked PATH. No local eSpeak output or latency is claimed; only the backend's subprocess behavior is unit-tested. |

### Pending validation

- Review and pin the AI4Bharat TTS fork and resolved dependencies, provision `kn.zip` locally, then run `JANAVANI_RUN_REAL_TTS=1 python -m pytest -q tests/test_tts_integration.py` with networking blocked. A Kannada speaker must validate all question/value/unit read-backs before claiming usable quality.
- Confirm model checkpoint licensing before redistribution. Install and verify eSpeak NG with `espeak-ng --voices=kn` only if evaluating the alternative; separately check pronunciation. Obtain approved prerecorded question WAVs if that fallback is needed.
- Real Indic-TTS synthesis latency, hardware playback, cache-hit measurements, and spoken yes/no model performance have not been measured. Unit tests use a local fake synthesizer and fake ASR responses.

## Unified AI pipeline integration

### Completed

- Added the central reusable [AI pipeline module](../ai_engine/pipeline/README.md) in `ai_engine/pipeline/` (`JanavaniPipeline`, `ModelLifecycleManager`, `MemoryConfig`, `InteractiveFormAssistant`, CLI entrypoint, and explicitly labeled simulation helpers).
- Reused existing modules without duplicating logic: `ai_engine.asr.audio.load_wav` for WAV validation and 16 kHz mono resampling, `SpeechRecognizer` for Kannada transcription, `Translator` for Kannada-to-English translation, and `FormEngine`, `FormSession`, and `FieldRule` against [the v1 agricultural loan contract](../packages/contracts/forms/agricultural_loan.v1.schema.json) for extraction and validation.
- Added backwards-compatible lifecycle and memory-saving controls to [SpeechRecognizer](../ai_engine/asr/recognizer.py) (`is_loaded`, `load()`, `unload()`, `transcribe_waveform()`) and [Translator](../ai_engine/translation/translator.py) (`is_loaded`, `unload()`, configurable `num_beams` and `torch_dtype`), preserving all existing unit test contracts.
- Implemented `JanavaniPipeline.process(...)` supporting both Kannada audio (`audio_path`) and Kannada text (`kannada_text`) with expected `field_id` context, executing `input_validation` → `audio_preprocessing` → `kannada_transcription` → `english_translation` → `field_extraction` → `validation` → `confirmation_request`, returning structured `PipelineResponse` payloads with per-stage statuses, timings, validation summary, confirmation prompt, lifecycle snapshot, and `failed_stage` error tracking.
- Implemented `ModelLifecycleManager` to prevent unnecessary repeated model loading across turns and `MemoryConfig` presets (`standard`, `balanced`, `low_memory`) supporting sequential ASR unloading before translation, full post-stage unloading with garbage collection, configurable beam width, and precision selection.
- Added `InteractiveFormAssistant` (`python -m ai_engine.pipeline assist`) walking sequentially through the agricultural loan schema, supporting Kannada text, `audio:<wav>`, and manual English fallback/correction (`en:<value>`), explicit confirm/reject/correct actions, and validated JSON export of completed fictional applications (`CompletedApplicationExport`).
- Added terminal CLI commands (`python -m ai_engine.pipeline run`, `assist`, and `demo`) plus end-to-end and unit tests in [tests/test_pipeline.py](../tests/test_pipeline.py) and opt-in real-model offline test in [tests/test_pipeline_integration.py](../tests/test_pipeline_integration.py).

### Checks

| Command or method | Result |
| --- | --- |
| `~/.cache/janavani-ai/bin/uv pip check --python ~/.cache/janavani-ai/asr-venv/bin/python` | Passed for all 88 installed packages in Ubuntu WSL 2 (`Python 3.11.18`). |
| `~/.cache/janavani-ai/asr-venv/bin/python -m pytest -q -rs tests` | 202 passed, 4 skipped (opt-in real-checkpoint integration tests in `test_asr_integration.py`, `test_translation_integration.py`, and `test_pipeline_integration.py`). Audio preprocessing and form extraction/validation ran real code; ASR and translation model inference used test doubles and curated fixtures. |
| `~/.cache/janavani-ai/translation-venv/bin/python -m pytest -q -rs tests` | 21 passed, 7 skipped (`soundfile`, `pydantic`, and `indic_transliteration` are not installed in `translation-venv`). |
| `~/.cache/janavani-ai/asr-venv/bin/python -m compileall -q ai_engine tests` and `git check-ignore -v artifacts/applications/fictional_loan.json` | Passed. Generated JSON export path under `artifacts/` is ignored by `.gitignore`. |
| `~/.cache/janavani-ai/asr-venv/bin/python -m ai_engine.pipeline run --field land_area --text 'ಎರಡೂವರೆ ಎಕರೆ' --skip-translation` | Exited 0 using real `FormEngine` extraction (`{"land_area": 2.5, "land_unit": "acres"}`, `validation=valid`, `total=1.38 ms`). |
| `~/.cache/janavani-ai/asr-venv/bin/python -m ai_engine.pipeline run --field land_area --text 'ಎರಡೂವರೆ ಎಕರೆ'` | Exited 1 as expected without local weights; reported `FAILED STAGE: english_translation (ModelUnavailableError)`. |
| `~/.cache/janavani-ai/asr-venv/bin/python -m ai_engine.pipeline demo` | Exited 1 and reported missing local reviewed ASR (`~/.cache/janavani-ai/asr-hub`) and translation (`artifacts/models`) checkpoints. |
| `~/.cache/janavani-ai/asr-venv/bin/python -m ai_engine.pipeline demo --simulate --json` | Exited 0 with `[SIMULATED DEMONSTRATION]` label. Ran real `load_wav` audio preprocessing on a synthetic 16 kHz WAV and real `FormEngine`/`FormSession` validation across a 10-field sequential walkthrough, error-stage tracking (`failed_stage=audio_preprocessing`), validation rejection (`age=17`), and JSON export using simulated ASR/translation doubles. |
| Interactive CLI `assist --simulate --output /tmp/test_assist_loan.json` (UTF-8 stdin across all schema fields) | Exited 0. Completed all 10 agricultural loan fields (`land_area` + `land_unit` combined) with `translator_load_count=1`, `translator_cache_hits=8`, and exported valid `CompletedApplicationExport` JSON. |

### Pending validation and blockers

- Real end-to-end neural inference (`test_pipeline_integration.py`, `test_asr_integration.py`, `test_translation_integration.py`) remains blocked until gated Hugging Face access is granted and reviewed checkpoints for IndicConformer (`2a77d305038dfc502fd9464e7d028b90381976cb`) and IndicTrans2 (`d66a2122ad6d28184f3dc3797b652bd80ae3f65f`) plus a consented fictional Kannada WAV are provisioned locally. Real end-to-end model latency and peak RSS under `standard`, `balanced`, and `low_memory` modes remain unmeasured until real weights are provisioned.

## Phase 2 · Kannada speech recognition

### Completed

- Added the [Kannada speech module](../ai_engine/asr/README.md). It reads a local WAV, mixes stereo to mono, resamples to 16 kHz, and rejects missing, unsupported, empty, near-silent, and over-30-second recordings. It uses the official IndicConformer 600M CTC call with Kannada code `kn` and returns the original Unicode transcript.
- Added a local ASR cache pinned to `2a77d305038dfc502fd9464e7d028b90381976cb`. Checkpoint loading requires a review record for the model Python, config, and TorchScript preprocessor. The loader uses local-only Hugging Face mode. The guide compares the baseline with the smaller official Kannada NeMo checkpoint. [600M model card](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) · [Kannada NeMo model card](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large)
- The CLI passes the Kannada transcript to the existing IndicTrans2 API and displays both texts with separate stage timings. The existing translation source and configuration hashes matched before and after this change.
- Added a separate optional microphone-to-WAV CLI and a [local folder for fictional recordings](../fixtures/kannada_audio/README.md). Git ignores the recordings by default.

### Checks

| Command or method | Result |
| --- | --- |
| `uv pip check` in `~/.cache/janavani-ai/asr-venv` | Passed for all 74 installed packages. Python 3.11.18, PyTorch and TorchAudio 2.9.1 CPU, ONNX and CPU ONNX Runtime 1.20.1, SoundFile 0.13.1, and the pinned translation dependencies were installed in a separate WSL environment. |
| `python -m pytest -q -rs tests` in the ASR environment | 44 passed, 3 real-model tests skipped. Audio tests used generated WAV signals. Model and microphone unit tests used doubles. |
| `python -m pytest -q -rs tests` in the original translation environment | 21 passed, 4 skipped. The speech unit module skipped because that environment has no SoundFile. |
| Runtime import and offline CLI smoke checks | CPU ONNX Runtime and Transformers AutoModel imported successfully. A valid synthetic WAV reached the IndicConformer loader and returned the expected cache-missing error. |
| `python -m compileall -q ai_engine/asr tests`, both CLI help commands, and `git check-ignore` | Passed. The fictional WAV path is ignored. |
| Anonymous Hugging Face file probes | The pinned ASR config and Python wrapper both returned HTTP 401 `GatedRepo`. The exact model-provided code could not be reviewed or run in this session. |

### Pending validation

- Use the [model setup and recording steps](../ai_engine/asr/README.md) to review and provision both checkpoints, record a fictional Kannada WAV, and run the real speech and speech-to-translation integration tests. Real transcripts, recognition quality, both stage timings, and physical microphone capture remain unverified. This work stops at speech recognition.

## Phase 1 · Desktop Kannada-to-English translation

### Completed

- Implemented the [translation module](../ai_engine/translation/README.md) in `ai_engine/translation/` as requested. It validates short Kannada answers, preprocesses with IndicTransToolkit, encodes with the model tokenizer, generates English with IndicTrans2, and postprocesses the answer. It keeps one model and tokenizer in memory per process and supports CPU and optional CUDA selection.
- Pinned AI4Bharat's distilled Indic-to-English 200M checkpoint to `d66a2122ad6d28184f3dc3797b652bd80ae3f65f`. The loader uses only locally provisioned files and checks a review record for the exact Python and configuration files before allowing custom code to load. The CLI also supports explicit Hugging Face offline mode. [Official example and installation files](https://github.com/AI4Bharat/IndicTrans2/tree/main/huggingface_interface) · [Checkpoint](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M)
- Created an isolated WSL virtual environment at `~/.cache/janavani-ai/translation-venv` with Python 3.11.18, PyTorch 2.9.1+cpu, Transformers 4.57.6, IndicTransToolkit 1.1.1, and the pinned test dependencies. Setup used user-local uv and did not replace system Python.
- Added a CLI and benchmark, plus [50 fictional answers](../ai_engine/translation/data/fictional_form_answers.jsonl) across agricultural loans, banking, and insurance. All five requested Kannada examples are included. The English reference answers are separate from any generated model output.

### Checks

| Command or method | Result |
| --- | --- |
| `uv pip check` in Ubuntu WSL 2 | Passed. All 62 installed packages passed the dependency check. |
| `python -m pytest -q tests` in the Ubuntu virtual environment | 21 passed and one real-model test was skipped. The unit tests use model doubles. |
| Official `IndicProcessor.preprocess_batch` on the 50-answer corpus | Passed. All 50 answers acquired the `kan_Knda eng_Latn` language tags. This check exercised real preprocessing. |
| `python -m compileall -q ai_engine/translation tests` and CLI `--help` | Passed. |
| `python -m ai_engine.translation translate --offline --metrics 'ನನ್ನ ಹೆಸರು ರಮೇಶ್'` | Exited with code 1 and reported missing model files from the local cache. |
| Anonymous Hugging Face revision and file-access checks | The public metadata returned the pinned commit. The checkpoint's Python file returned HTTP 401 with `GatedRepo`, so the exact checkpoint code could not be reviewed or executed. |

### Pending validation

- Obtain gated access and run the [manual download and code-review steps](../ai_engine/translation/README.md) locally. Then run the real-model integration test and a disconnected benchmark of the 50-answer corpus. Real translations, semantic correctness, latency, peak RSS, and CUDA inference remain unmeasured.

## Phase 0 · December 1, 2026

### Completed

- Inspected the workspace. The only original file was [the three-page project brief](../ep-2.pdf). Extracted its text with pypdf, rendered all three pages with PyMuPDF, and inspected the renders. Removed the temporary readers and renders afterward.
- Initialized a local Git repository on `main` with `git init -b main`. Created seven module directories with ownership notes, the root instructions and configuration files, and the architecture and phase plan.
- Verified documented model and runtime paths against upstream sources. The compatibility table in [ARCHITECTURE.md](ARCHITECTURE.md) records the desktop and Android validation still required.

### Tool audit

| Area | Observed on this laptop | Missing or still to verify |
| --- | --- | --- |
| Windows and editor | Windows x64 build 26200, 15.7 GiB reported RAM, Git 2.51.0, VS Code 1.148.0. | Native Windows is ready to edit the project. |
| Windows Python and API | Python 3.13.7, pip 25.2, and Python's SQLite 3.50.4. | FastAPI, SQLAlchemy, Alembic, Psycopg, Pytest, and the checked ML packages were absent from the audited Windows interpreter. Install project dependencies in their own environments as needed. |
| Ubuntu WSL 2 | Ubuntu 26.04 LTS, Python 3.14.4, Linux Git, and a `psql` client. | The system Python has neither pip nor ensurepip. No Linux `uv`, Conda, FFmpeg, CMake, or GCC was found on PATH. The checked audio development packages were absent. Start the translation baseline with an isolated managed Python. |
| Desktop GPU | Windows `nvidia-smi` reported an NVIDIA GeForce RTX 3050 Laptop GPU with 6144 MiB VRAM and driver 610.91. | CUDA inference and WSL GPU access remain unverified. Phase 1 targets the CPU. |
| Java and Android | Java and javac 24.0.1 on PATH. | Android Studio and SDK tools were absent from PATH and the checked locations, and Android/JDK environment variables were unset. Android Studio, SDK Platform-Tools, a compatible Gradle JDK, and a test device come later. The project will use its Gradle Wrapper. |
| Web | Node.js 22.18.0 and npm 10.9.3. | Install React, Vite, and Tailwind CSS inside the dashboard when it is scaffolded. |
| PostgreSQL and containers | Docker Desktop 4.79.0, Docker CLI 29.5.3, and Compose v5.1.4. Ubuntu exposes a PostgreSQL client. | The Docker engine was unreachable during the check. PostgreSQL was absent from the checked Windows paths and service list, and server availability in Ubuntu remains unverified. |

### Command log

| Check | Commands or tools used | Observed outcome |
| --- | --- | --- |
| Workspace and source preservation | `Get-ChildItem`, `rg --files`, `git status --short --branch`, `Get-FileHash -Algorithm SHA256` | Found one original file and no Git repository. Saved the initial PDF checksum for comparison. |
| Windows tool audit | `Get-Command`, `Get-Service`, registry and SDK path checks, `git --version`, `code --version`, `py -0p`, `python --version`, `python -m pip --version`, import discovery, `node --version`, `npm.cmd --version`, `java -version`, `javac -version`, and `nvidia-smi` | Versions and missing tools are recorded above. Used Node system information after PowerShell system inventory calls were denied. |
| WSL and containers | `wsl.exe --list --verbose`, Ubuntu OS and tool probes, `docker --version`, `docker compose version`, and `docker info` | Confirmed Ubuntu and docker-desktop are WSL 2 distributions. The sandbox blocked the first WSL probes and a permitted retry supplied the Ubuntu inventory. Docker engine connection was unavailable. |
| PDF review | Local-target `python -m pip install`, `pypdf.PdfReader`, and `pymupdf` page rendering | Reviewed all three pages. The first download and initial reader import were blocked under sandbox restrictions and worked with approved retries. Temporary tooling was removed. |
| Git initialization | `git init -b main` | Created the local repository. |

### Initialization verification

| Check | Command or method | Result |
| --- | --- | --- |
| Files and documentation | Inline `python -` assertions and `git ls-files --others --exclude-standard` | Passed. Found 14 scaffold files, seven module directories, 39 valid relative links, and seven phases with acceptance criteria. UTF-8 and whitespace checks passed. Verified temporary files were removed. |
| Configuration and ignore rules | Inline environment-example checks and `git check-ignore -q -- <path>` | Passed. Verified five settings with a blank database URL, 19 ignored paths, and six paths that Git can track. |
| Source and repository | SHA-256 comparison and `git status --short --branch --untracked-files=all` | Passed. The original PDF hash matched. Local branch `main` has no commits or remotes. |

### Remaining work and blockers

- Phase 1 begins with a WSL Python environment and access to the gated IndicTrans2 200M model. Model access, dependency resolution, and local inference are pending.
- Android Studio and the SDK are later setup tasks. Locate a physical ARM64 test device and confirm the availability of a 2 GB RAM handset for the low-memory target.
- Recheck Docker engine or local PostgreSQL server availability before the API and sync phase.
- No model weights were downloaded, and no benchmarks or application test suites ran. The application modules currently contain responsibility notes.
