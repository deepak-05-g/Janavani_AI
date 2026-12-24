# Architecture

This is the planned design for a fictional agricultural loan, bank, and insurance demo. The Android app owns the offline experience. The server accepts confirmed English form values when reachable and makes them available to authorized reviewers.

## User and data flow

```mermaid
flowchart TD
    A[One Kannada answer from the microphone] --> B[Local speech recognition]
    B --> C[Translate free text and parse structured values]
    C --> D[Validate the active English form field]
    D --> E[Read the proposed value back in Kannada]
    E --> F{User confirms or corrects}
    F -- Correct --> A
    F -- Confirm --> G[Save the confirmed field in an encrypted draft]
    G --> H[Review and queue the completed form]
    H --> I[WorkManager uploads when connected]
    I --> J[FastAPI validates and deduplicates in PostgreSQL]
    J --> K[Authorized reviewer opens the demo dashboard]
    J -- Acknowledgment --> L[Device keeps a minimal receipt]
```

The app prompts for a specific field, so the form template can distinguish land area, crop name, survey identifier, and other answers before any translation runs. IndicConformer converts speech to Kannada text. The app uses IndicTrans2 for free text. Deterministic parsers handle numbers, dates, units, and identifiers, preserving details such as leading zeros. Label maps and a review prompt handle ambiguous names and crop terms. The user can see the proposed English value, hear a Kannada rendering of that same value, and correct it by voice or touch. Typed entry remains available when speech recognition is unavailable. Require confirmation for each field and a separate final action to queue the complete form.

Templates are available locally. The real workflow must work after the approved model files have been provisioned and verified. Voice capture is temporary. The server receives the minimum confirmed values, template version, and review flags needed for the demo. Keep recordings and unconfirmed transcript text on the device only for immediate processing and discard them when the interaction is finished. The simulated institution uses fictional identifiers and reviewers see masked identifier display values.

## Module responsibilities

| Module | Owns | Technology and reason |
| --- | --- | --- |
| [Android](../apps/android/) | Audio capture and playback, field state, confirmation, device model adapters, local drafts, and sync scheduling. | Kotlin and Jetpack Compose for Android screens. SQLite stores structured drafts, SQLCipher encrypts them, and WorkManager schedules persistent background sync under a network constraint. |
| [API](../services/api/) | Input validation, authorization, submission and receipt endpoints, deduplication, and audit events without field values. | FastAPI provides typed HTTP request handling. SQLAlchemy maps server records to PostgreSQL, which supplies database constraints and transactions. Add Alembic for versioned migrations. |
| [Admin](../apps/admin/) | Authorized list and detail views, field review flags, and clear loading and failure states. | React renders the dashboard, Vite runs and builds it, and Tailwind CSS supplies styling utilities. All data access goes through FastAPI. |
| [ML](../ml/) | Python reference inference, input preparation, model manifests, evaluation, desktop optimization, and Android export. | PyTorch and the upstream model tooling establish reference behavior. Compare CTranslate2 on desktop. Evaluate ONNX Runtime's Android package against real model artifacts on a phone. |
| [AI pipeline](../ai_engine/pipeline/) | Local orchestration, Kannada question/read-back audio, and explicit voice/manual confirmation. | `ai_engine/pipeline/` contains the CLI confirmation flow and Indic-TTS/eSpeak NG adapters; the separate `ai_engine/tts/` module uses MMS VITS. The MMS path has a desktop-validated ONNX export candidate, but no Android runtime integration yet. See the [mobile feasibility report](MOBILE_AI_FEASIBILITY.md). Prerecorded question WAVs and typed confirmation remain available when synthesis or ASR cannot run. |
| [Contracts](../packages/contracts/) | Versioned templates and schemas for submissions, receipts, and errors. | JSON is portable between Python, Kotlin, and the dashboard. Stable field IDs keep UI labels independent of stored values. |
| [Fixtures](../fixtures/) | Fictional reference answers, expected normalized values, and approved sample audio for tests. | Keep inputs, expected outputs, and actual inference results distinguishable to make comparisons repeatable. |
| [Infrastructure](../infra/) | Repeatable local database setup and test-environment configuration. | Use Docker Compose if the existing engine is available or a local PostgreSQL instance if preferred. Separate deployment configuration from application logic. |

Use Pytest for Python checks and Android JVM tests for fast form-logic feedback. Use Android instrumentation for checks that need the OS, such as SQLCipher, Keystore, permissions, and WorkManager. [Pytest guide](https://docs.pytest.org/en/stable/getting-started.html) · [Android testing guide](https://developer.android.com/training/testing/fundamentals)

## Local storage and synchronization

1. Keep drafts, confirmed snapshots, and outbox rows in an app-private SQLCipher database. Generate a random database passphrase and encrypt it with a wrapping key held by Android Keystore. Persist the wrapped passphrase and its required metadata. Exclude the database and wrapped passphrase from backups. Surface key loss as a storage error and use an explicit recovery flow. [SQLCipher for Android](https://github.com/sqlcipher/sqlcipher-android) · [Android Keystore](https://developer.android.com/privacy-and-security/keystore)
2. On final confirmation, atomically save an immutable form snapshot and its pending outbox row. Generate and persist a random submission UUID once, to serve as the idempotency key for that snapshot. Use the encrypted outbox as the durable queue. WorkManager gets only work identifiers. Enqueue after commit and reconcile pending rows on app start and through a periodic recovery job so an interruption between commit and scheduling is recoverable.
3. WorkManager checks for connectivity and attempts delivery over HTTPS outside explicitly local development. Retry timeouts and transient server failures with exponential backoff. Treat expired authorization as requiring a refresh or sign-in. Preserve the queued snapshot and show actionable rejected or conflict states. [WorkManager constraints and retries](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work)
4. FastAPI authenticates the uploader and validates the template version and payload. In one PostgreSQL transaction, enforce uniqueness on the authenticated submitter and submission UUID. Persist the submission and the receipt together. A retry with the same key and canonical payload returns the existing receipt, including after a lost response. A different payload under the same key returns a conflict and preserves the original submission.
5. After acknowledgment, persist a receipt with the submission ID and timestamp, then remove the local payload and outbox entry in one transaction. Until that commit, the device may retry safely. The dashboard reads only authorized API data. WorkManager schedules attempts when resources and connectivity allow. Database deduplication makes those repeated attempts produce one stored submission.

## Model compatibility

The following findings describe published support. Local inference and model exports still need to pass the relevant phase gates.

| Component | Documented path | What to verify in Janavani AI |
| --- | --- | --- |
| IndicTrans2 | AI4Bharat lists `kan_Knda` and `eng_Latn`. The gated `ai4bharat/indictrans2-indic-en-dist-200M` model card uses Transformers, PyTorch, and IndicTransToolkit. The toolkit lists Linux and macOS and says Windows is untested. [Repository](https://github.com/AI4Bharat/IndicTrans2) · [Model card](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M) · [Toolkit requirements](https://github.com/VarunGumma/IndicTransToolkit#pre-requisites) | Start with CPU on WSL. Review and pin the model code. Verify tokenizer and pre/post-processing in the reference implementation and on Android, including generation and language tags. |
| IndicConformer | The AI4Bharat multilingual 600M card lists Kannada (`kn`), 16 kHz mono preprocessing, CTC/RNNT decoding, and a Python wrapper using ONNX Runtime. The gated Kannada-specific checkpoint lists a 120M-parameter encoder and a NeMo path. [Multilingual card](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) · [Kannada checkpoint](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large) | Start with the documented Kannada NeMo or multilingual reference on WSL, using an isolated speech environment. Check feature extraction, tokenization, decoding, and exportability. The multilingual ONNX graphs still need device testing and a native implementation of their surrounding Python pipeline. |
| Indic-TTS | AI4Bharat lists Kannada (`kn`), publishes the `kn.zip` FastPitch/HiFi-GAN checkpoint, and licenses the source repository MIT. Its inference setup requires Linux audio/text dependencies and its unpinned stack includes Numba 0.56.2, which excludes Python 3.11+. [Project](https://github.com/AI4Bharat/Indic-TTS) · [Inference guide](https://github.com/AI4Bharat/Indic-TTS/tree/master/inference) · [v1 checkpoints](https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release) | Run in a separate reviewed Python 3.10 environment. The checkpoint archive does not state its own license on the release page. Validate the real model, text processing, and speaker-readback quality before claiming production-ready or Android offline TTS. |
| eSpeak NG | The project language table lists Kannada (`kn`) and the source is GPL-3.0. It is an offline system executable, not an automatically selected fallback. [Language table](https://github.com/espeak-ng/espeak-ng/blob/master/docs/languages.md) · [License](https://github.com/espeak-ng/espeak-ng/blob/master/COPYING) | Confirm `espeak-ng --voices=kn` on the target installation and have Kannada speakers assess pronunciation. The executable was not installed on the development machine during this change. |
| CTranslate2 | Its Python wheels target Linux x86-64/AArch64, macOS, and Windows x64, with INT8 CPU support on ARM64. AI4Bharat publishes IndicTrans2 CT2 model directories. Neither fact establishes an Android runtime. [CTranslate2 installation](https://opennmt.net/CTranslate2/installation.html) · [IndicTrans2 CT2 inference](https://github.com/AI4Bharat/IndicTrans2#ct2-inference) | Desktop CT2 FP32/INT8 conversion and inference remain blocked by missing local weights and runtime. An Android port would require NDK/JNI evaluation. |
| ONNX Runtime | Microsoft publishes the `onnxruntime-android` Java/Kotlin AAR with CPU execution; XNNPACK and NNAPI are optional and device/operator dependent. A pinned 1.22.0 AAR's ARM64 JNI libraries were inspected, and the MMS VITS graph passed three variable-length desktop CPU runs. [Mobile guide](https://onnxruntime.ai/docs/tutorials/mobile/) · [Android install](https://onnxruntime.ai/docs/install/#install-on-android) · [Compatibility](https://onnxruntime.ai/docs/reference/compatibility.html) | The TTS graph and Android source sample are not Android-tested. No Android SDK/device was available, and no model inference on ARM64 is claimed. See [MOBILE_AI_FEASIBILITY.md](MOBILE_AI_FEASIBILITY.md). |

Keep each model revision, runtime, source license, and artifact checksum in an eventual reproducible manifest. Large model files belong in local ignored storage. Benchmark the desktop quantization path and the Android deployment path independently. On-device provisioning must leave enough space for the models and be tested with all network connections disabled after setup.

## Relationship to the project brief

The [brief](../ep-2.pdf) proposes local Kannada speech processing, English field filling, Kannada read-back, encrypted storage, network retries, and an optional reviewer dashboard. This plan uses 50 fictional form answers for the translation baseline and uses recorded speech of fictional answers for later tests. The low-memory phone goal remains a device acceptance test. Reviewer access to recordings and integration with real institutions are outside the demo.
