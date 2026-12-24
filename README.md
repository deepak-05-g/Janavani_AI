# Janavani AI

**Offline Kannada Voice-Assisted English Form Filling System**

Janavani AI is an academic portfolio project for filling English agricultural loan, bank, and insurance forms with spoken Kannada. The planned Android workflow records one answer at a time, proposes a value for the active field, reads it back in Kannada, and asks the user to confirm or correct it. Confirmed forms are saved on the phone and synced to a demonstration server when connectivity returns. The portfolio uses fictional data and a simulated institution.

## Current status

The repository includes desktop Kannada ASR, translation, form extraction, and a unified CLI pipeline with explicit field confirmation. The new local TTS and spoken-confirmation path is implemented with test doubles; real Kannada model validation remains pending. Android, API, and dashboard modules remain planned. See the [progress log](docs/PROGRESS.md) for verified work and blockers.

The [project brief](ep-2.pdf) provides the workflow and evaluation goals. The [official IndicTrans2 repository](https://github.com/AI4Bharat/IndicTrans2) documents Kannada-to-English translation and the desktop CTranslate2 inference path.

## Repository layout

| Path | Purpose |
| --- | --- |
| [apps/android/](apps/android/) | Kotlin and Jetpack Compose app for voice capture, field review, encrypted storage, and background sync. |
| [apps/admin/](apps/admin/) | React, Vite, and Tailwind CSS dashboard for reviewing demo submissions. |
| [services/api/](services/api/) | FastAPI service and PostgreSQL access through SQLAlchemy. |
| [ml/](ml/) | Python reference inference, model evaluation, and Android export experiments. |
| [packages/contracts/](packages/contracts/) | Versioned form definitions and shared request and response formats. |
| [fixtures/](fixtures/) | Fictional examples and reference values for demos and tests. |
| [infra/](infra/) | Local infrastructure and repeatable test-environment configuration as services are added. |
| [docs/](docs/) | Architecture, phased acceptance criteria, and a record of work and checks. |

## Project files

| File | What it does |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Records project rules that apply to future contributors and coding agents. |
| [.gitignore](.gitignore) | Keeps local secrets, model weights, databases, and build output out of Git. |
| [.env.example](.env.example) | Names the planned configuration settings and gives safe local defaults. Create a module-local environment file when that module has a loader. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Explains responsibilities, how data moves, and which model and runtime paths are documented. |
| [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) | Gives each phase an implementation scope and measurable acceptance criteria. |
| [docs/PROGRESS.md](docs/PROGRESS.md) | Tracks completed work, commands, observed tool versions, and blockers. |

## Development on Windows

Use VS Code and native Windows tooling for the API and dashboard. Use Android Studio on Windows for Kotlin, the SDK, and device testing. Use the existing WSL Ubuntu distribution for the IndicTransToolkit translation baseline and Linux-oriented speech tooling. Keep Windows and Ubuntu virtual environments separate. Run Linux-heavy builds and keep the model cache on the WSL filesystem. [Microsoft WSL filesystem guidance](https://learn.microsoft.com/en-us/windows/wsl/filesystems)

For the interactive CLI, use `python -m ai_engine.pipeline assist --play-audio` after provisioning a local speech backend. Follow the model, offline fallback, and playback setup in the [pipeline guide](ai_engine/pipeline/README.md). No cloud TTS is used.
