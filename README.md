# Janavani AI

**Offline Kannada Voice-Assisted English Form Filling System**

Janavani AI is an academic portfolio project for filling English agricultural loan, bank account, and agricultural insurance applications using spoken Kannada, deterministic field rules, Kannada read-back confirmation, SQLCipher-encrypted local persistence, WorkManager background synchronization, a FastAPI + PostgreSQL backend, and a React + TypeScript reviewer dashboard. All demonstration records use fictional personal, land, and banking data for a simulated institution.

## Architecture Overview

```mermaid
flowchart LR
    U[Kannada Speaker / Operator] -->|Voice or Manual Input| A[Android App · Compose + Room/SQLCipher]
    A -->|On-Device STT / ICU / ML Kit / Simulated Demo| B[Field Validation & Kannada Read-Back]
    B -->|Explicit Field & Final Confirm| C[(Encrypted Snapshot + Outbox UUID)]
    C -->|WorkManager when Online + Idempotency-Key| D[FastAPI Service]
    D -->|Transactional Deduplication| E[(PostgreSQL 17)]
    E -->|Masked Sensitive Fields & Audit Events| F[React Reviewer Dashboard]
    D -->|Receipt UUID + Timestamp| A
```

## Module Layout

| Path | Responsibility | Stack |
| --- | --- | --- |
| [apps/android/](apps/android/) | Voice/manual capture, shared schema validation, Kannada read-back, SQLCipher + Android Keystore vault, WorkManager sync. | Kotlin, Jetpack Compose, Room, SQLCipher 4.9, WorkManager, ML Kit Translate |
| [apps/admin/](apps/admin/) | Reviewer login, stats, search/filter/pagination, submission detail, masked identifiers, review decisions, print/PDF export, audit history. | React 19, TypeScript, Vite 6, Tailwind CSS 4 |
| [services/api/](services/api/) | REST API, RBAC auth, contract validation, transactional idempotency, survey-number masking, audit logs, OpenAPI docs. | FastAPI, SQLAlchemy 2, Alembic, Pydantic, PostgreSQL 17 |
| [ai_engine/](ai_engine/) | Desktop Kannada ASR wrapper (`ai_engine/asr`), IndicTrans2 wrapper (`ai_engine/translation`), MMS-TTS / Indic-TTS (`ai_engine/tts`), schema extractor (`ai_engine/forms`), CLI assistant (`ai_engine/pipeline`). | Python 3.11, PyTorch, Transformers, IndicTransToolkit, SoundFile |
| [ml/](ml/) | Evaluation harness (`ml/evaluate.py`) for Kannada extraction, three-form round trips, audio guardrails, and offline MMS-TTS latency/RSS. | Python 3.11 |
| [packages/contracts/](packages/contracts/) | Shared v1 JSON Schemas (`agricultural_loan`, `bank_account`, `agricultural_insurance`) consumed by Python, Kotlin, FastAPI, and React. | JSON Schema Draft 2020-12 |
| [fixtures/](fixtures/) | Fictional sample submissions (`fixtures/submissions.json`) and test fixtures. | JSON / JSONL |
| [infra/](infra/) | Docker Compose stack (`postgres`, `api`, `admin`) for local verification and demos. | Docker Compose |

## Screenshots

### Android Application (API 31 Emulator)

| Form Selection & Vault Status | Kannada Prompt & Read-Back Confirmation |
| --- | --- |
| ![Android Home](docs/screenshots/android-home.png) | ![Android Read-Back](docs/screenshots/android-form-readback.png) |

### Reviewer Dashboard (Live FastAPI + PostgreSQL)

| Reviewer Sign-In | Submission Detail & Masked Survey Number | Audit History |
| --- | --- | --- |
| ![Admin Login](docs/screenshots/admin-login.png) | ![Admin Dashboard](docs/screenshots/admin-dashboard.png) | ![Admin Audit](docs/screenshots/admin-audit.png) |

## Quick Start

### 1. Run Backend + PostgreSQL + Admin Dashboard (Docker Compose)

```powershell
docker compose -f infra/docker-compose.yml up -d --build
```

- **FastAPI & OpenAPI Docs**: http://localhost:8000/docs
- **Reviewer Dashboard**: http://localhost:5173
- **Development Demo Credentials** (seeded only when `JANAVANI_ENV=development` and `JANAVANI_SEED_DEMO_USERS=true`):
  - Submitter: `submitter@janavani.demo` / `demo-submitter-pass`
  - Reviewer: `reviewer@janavani.demo` / `demo-reviewer-pass`

### 2. Desktop AI Engine (Ubuntu WSL 2)

```bash
export HF_HUB_OFFLINE=1 JANAVANI_RUN_MMS=1
~/.cache/janavani-ai/asr-venv/bin/python -m pytest -q -rs tests
~/.cache/janavani-ai/asr-venv/bin/python ml/evaluate.py --include-mms
~/.cache/janavani-ai/asr-venv/bin/python -m ai_engine.pipeline assist --play-audio --simulate
```

See [ai_engine/asr/README.md](ai_engine/asr/README.md), [ai_engine/translation/README.md](ai_engine/translation/README.md), and [ai_engine/tts/README.md](ai_engine/tts/README.md) for gated Hugging Face model download, review, and verification steps.

### 3. Android Application (Windows)

```powershell
cd apps\android
.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug :app:connectedDebugAndroidTest
```

The debug APK is written to `apps/android/app/build/outputs/apk/debug/app-debug.apk`. Follow [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) for end-to-end airplane-mode testing and synchronization.

## Privacy, Security, and Known Limitations

- **Offline-first privacy**: Voice audio and unconfirmed transcripts stay on the device; only confirmed English fields, template version, and review flags are synchronized. Sensitive identifiers (`survey_number`) are masked (`••••2A`) in reviewer responses and excluded from audit logs.
- **Encrypted local vault**: Android stores drafts, confirmed snapshots, and outbox rows in SQLCipher with an `AndroidKeyStore`-wrapped random passphrase in `noBackupFilesDir` (`allowBackup="false"`).
- **Verified vs. pending hardware/model checks**:
  - Verified locally: 232 Python tests (including offline MMS-TTS `facebook/mms-tts-kan`), 95 Kannada extraction benchmark cases (`66/66` valid exact matches, `29/29` negative rejections), 4 PostgreSQL-backed FastAPI tests (including 10 concurrent identical idempotent submissions), 3 React Vitest component tests + Vite build + live Playwright smoke check, 6 Android JVM unit tests, and 9 Android emulator instrumentation tests (`janavani-api31`, Android 12).
  - Remaining blockers: Gated AI4Bharat ASR (`ai4bharat/indic-conformer-600m-multilingual`) and translation (`ai4bharat/indictrans2-indic-en-dist-200M`) weights are not locally provisioned (Hugging Face 401 without accepted gated token), so real desktop WER/BLEU/CT2 INT8 parity and physical 2 GB ARM64 phone memory/latency budgets remain unmeasured until hardware and gated access are provisioned.

## Documentation

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · System architecture & data flow
- [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) · Phased plan and acceptance criteria
- [docs/MOBILE_AI_FEASIBILITY.md](docs/MOBILE_AI_FEASIBILITY.md) · Mobile runtime & 2 GB RAM feasibility study
- [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) · Step-by-step demonstration guide
- [docs/PROGRESS.md](docs/PROGRESS.md) · Chronological verification log and measured results
