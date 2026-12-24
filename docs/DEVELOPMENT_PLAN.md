# Development plan

Implement one phase at a time. For every phase, record the exact commands, environment, test outcomes, and remaining blockers in [PROGRESS.md](PROGRESS.md). Counts and performance budgets below are acceptance targets. Actual results come from running the checks.

## Development environment

| Dependency | Recommended environment on this laptop | Why |
| --- | --- | --- |
| Git and VS Code | Windows for the main workspace. Use Linux Git and a VS Code WSL session for a Linux-side checkout if needed. | Keep tools close to their files. [Microsoft filesystem guidance](https://learn.microsoft.com/en-us/windows/wsl/filesystems) |
| Python, FastAPI, SQLAlchemy, Psycopg, Alembic, Pytest | Native Windows for API development, in a project virtual environment. Run the ML test suite in its own Ubuntu environment. | The API does not need the ML dependency stack. Use a PostgreSQL test database for database guarantees. [FastAPI environments](https://fastapi.tiangolo.com/virtual-environments/) · [SQLAlchemy PostgreSQL dialect](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html) |
| PostgreSQL | Use the existing Docker Desktop tooling on Windows once the engine is running, or a locally installed PostgreSQL server on Windows or Ubuntu. Choose one for development when the API phase starts. | PostgreSQL provides the transactional behavior used by server tests. A client binary alone cannot run those tests. [Windows packages](https://www.postgresql.org/download/windows/) · [Docker Desktop WSL 2 backend](https://docs.docker.com/desktop/features/wsl/) |
| React, Vite, Tailwind CSS | Native Windows with Node and npm. Use `npm.cmd` from PowerShell if the script shim is restricted. | Installed Node 22.18.0 satisfies the documented Vite 22.x minimum of 22.12. The module will get its own dependencies and lockfile in Phase 6. [Vite guide](https://vite.dev/guide/) · [Tailwind Vite setup](https://tailwindcss.com/docs/installation/using-vite) |
| Kotlin, Compose, Android Studio, Gradle, Android SDK | Native Windows. Use Android Studio's SDK Manager, a compatible embedded JDK, and the project's eventual Gradle Wrapper. | Choose the Gradle JDK for the pinned Android Gradle Plugin and Gradle versions. Use a physical Android phone for microphone and model performance checks. [Install Android Studio](https://developer.android.com/studio/install) · [Android build JDKs](https://developer.android.com/build/jdks) |
| SQLite, SQLCipher, WorkManager, Android Keystore, Android tests | Android SDK and Gradle on Windows, with the runtime exercised on an Android emulator or phone. | SQLCipher and WorkManager are app dependencies. Keystore and device tests need Android. [SQLCipher for Android](https://github.com/sqlcipher/sqlcipher-android) · [WorkManager](https://developer.android.com/develop/background-work/background-tasks/persistent/getting-started/define-work) · [Android tests](https://developer.android.com/training/testing/fundamentals) |
| PyTorch, Transformers, IndicTrans2, IndicTransToolkit | Ubuntu WSL 2 for the translation baseline. PyTorch itself offers Windows and Linux builds. | IndicTransToolkit's published setup targets Linux and macOS. Use CPU first and select compatible Python and package versions in an isolated environment. [PyTorch setup](https://pytorch.org/get-started/locally/) · [Toolkit requirements](https://github.com/VarunGumma/IndicTransToolkit#pre-requisites) |
| IndicConformer, matching audio stack, Indic-TTS | Ubuntu WSL 2 in separate speech environments where their dependencies differ. | The Kannada ASR reference uses AI4Bharat's NeMo fork. The TTS guide lists Linux audio dependencies. Match TorchAudio to PyTorch where it is needed. [Kannada ASR card](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large) · [Indic-TTS inference guide](https://github.com/AI4Bharat/Indic-TTS/tree/master/inference) · [TorchAudio installation](https://docs.pytorch.org/audio/stable/installation.html) |
| CTranslate2 and ONNX Runtime | CTranslate2 on Ubuntu or native Windows x64, with Ubuntu preferred for Linux-only model helpers. Export graphs in the reference ML environment and integrate ONNX Runtime's Android package from Windows. | Desktop and Android use distinct runtimes and artifacts. Test ABI, opset and operator compatibility on Android. [CTranslate2 installation](https://opennmt.net/CTranslate2/installation) · [ONNX Runtime mobile](https://onnxruntime.ai/docs/tutorials/mobile/) |

## Phase 0 · Project initialization

Create the monorepo layout, project instructions, safe configuration example, and planning docs. Read the three-page brief and verify model paths using upstream sources.

Acceptance criteria

- The seven planned modules each have a README describing their responsibilities. The six requested configuration and documentation files plus `PROGRESS.md` are present.
- Check relative documentation links and confirm Git ignores representative secret, database, build, and model paths while allowing the example configuration and Gradle wrapper.
- Record installed, missing, and unverified tooling, and verify the original PDF's SHA-256 is unchanged.

## Phase 1 · Desktop Kannada-to-English translation baseline

Run a small CPU-only Python reference with `ai4bharat/indictrans2-indic-en-dist-200M`, `kan_Knda` input, and `eng_Latn` output. Use reviewed, pinned upstream code and preprocessing. Keep model downloads and benchmark outputs out of Git.

Acceptance criteria

- Run three fictional Kannada sentences against the actual model with local files and networking disabled after provisioning. Record model revision and runtime versions. Make missing assets fail visibly.
- Evaluate 50 fictional Kannada text answers covering all three form categories and at least five field types. Keep the reference answers separate from actual translations. Report empty or failed outputs and the number of English outputs a Kannada/English reviewer judged correct.
- Record cold load time, warm per-answer latency at p50 and p95, and peak process resident memory on the laptop's CPU. Record the sample size, hardware, and repeat procedure. Run Pytest for preprocessing, language direction, and missing-model behavior.

Starting sequence for Phase 1

1. Open Ubuntu with `wsl -d Ubuntu`. Set up user-local [uv](https://docs.astral.sh/uv/getting-started/installation/) if needed. Start with Python 3.11 as a candidate, confirm the selected package versions publish compatible builds, and create a separate environment. The installed Ubuntu's system Python has no pip or ensurepip.

   ```bash
   uv python install 3.11
   mkdir -p ~/.cache/janavani-ai
   uv venv --python 3.11 ~/.cache/janavani-ai/translation-venv
   source ~/.cache/janavani-ai/translation-venv/bin/activate
   ```

2. Review [the gated model card](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M), accept its access conditions, and use an approved local credential store if prompted. Review the upstream revision and resolve and pin CPU-compatible PyTorch, Transformers, IndicTransToolkit, and test dependencies before downloading the model.
3. Add a narrow Kannada-to-English reference under `ml/` based on the model card. The upstream [example](https://github.com/AI4Bharat/IndicTrans2/blob/main/huggingface_interface/example.py) defaults to larger checkpoints in several directions. The upstream [install script](https://github.com/AI4Bharat/IndicTrans2/blob/main/huggingface_interface/install.sh) includes Conda and optional GPU-oriented dependencies. Use the explicit 200M Indic-to-English checkpoint and CPU dependencies for the baseline.
4. Start with the three-sentence offline smoke run, then complete the 50-answer evaluation and tests. Log the evidence before opening Phase 2.

## Phase 2 · Desktop speech, field rules, and Kannada read-back

Add real IndicConformer transcription, typed field conversion, and real Indic-TTS synthesis to the reference pipeline. Keep model adapters independent so each stage can be tested.

Acceptance criteria

- Measure word error rate on at least 50 Kannada recordings of fictional answers with reviewed reference transcripts. Record the decoder, normalization rules, sample count, and recording conditions.
- Compare translation-only output with typed field conversion and the review flow on the same 50 answers. Report exact field matches before and after confirmation. Reach at least 45 of 50 exact matches after confirmation, including correct formatting for verified numeric, unit, and identifier cases.
- Have a Kannada speaker check 10 synthesized read-backs against the proposed field values. Require 10 of 10 to express the same value and unit. Exercise a correction path and a missing-speech-model path. Run Pytest for the evaluation and field rules.

## Phase 3 · Android form flow and encrypted persistence

Build the Kotlin/Compose app with versioned templates, field review, and SQLCipher drafts. Test typed answers and clearly labeled mock speech while model deployment remains a separate phase.

Acceptance criteria

- Complete one fictional form for each of the three categories in airplane mode. Edit and confirm a proposed value, restart the process, and recover the correct draft. Save an outbox row only after final confirmation.
- Prove the database opens with the correct protected passphrase, fails with a wrong passphrase, and cannot be opened as ordinary SQLite. Test backup exclusion and the key-unavailable state in Android instrumentation.
- Inject a failure between the two writes in the final form/outbox transaction and verify that neither record commits. Run JVM unit tests and device instrumentation.

## Phase 4 · Real offline Android inference and optimization

Evaluate desktop CT2 FP32 and INT8 where a verified port exists. Independently package and validate Android-compatible ASR, translation, and synthesis artifacts.

Acceptance criteria

- Compare the CT2 variants on the same 50 inputs and machine. Report correctness, artifact size, peak memory, and cold and warm latency. Record any blocked conversion or missing compatible checkpoint explicitly.
- Verify model loading, preprocessing, and postprocessing on a physical ARM64 Android handset in airplane mode after provisioning. Complete at least 10 real spoken field interactions across all three form categories, including a spoken correction and audible Kannada read-back. Retain the verified manual fallback for failed recognition. Require all 10 interactions to save the confirmed, expected value after any correction.
- On a physical 2 GB RAM target, report cold and warm latency, peak total proportional set size (PSS), installed model size, and battery use over a documented run. Start with budgets of 8 seconds p95 from end-of-speech to audible read-back for 20 warm answers of at most five seconds, 700 MiB peak PSS, and 600 MiB on-disk model files. Passing on a larger device leaves the 2 GB target pending. Run airplane-mode instrumentation and record any unsupported artifact or exceeded budget.

## Phase 5 · API, PostgreSQL, and resilient synchronization

Implement the FastAPI endpoint, SQLAlchemy migrations, server authorization, and WorkManager uploader. Sync with the demo API once the phone reconnects.

Acceptance criteria

- On real PostgreSQL, send 10 concurrent equivalent requests with the same key and authenticated submitter. Require exactly one stored submission and the same receipt for every successful replay. A changed payload under the same key returns a conflict and leaves the first submission intact.
- Queue three fictional forms offline, interrupt transmission, simulate a response lost after server commit, and restart the app. After connectivity returns, verify one server row and one receipt per form. Ensure each device payload is kept until acknowledgment and removed afterward.
- Verify expired credentials, persistent rejection, timeout backoff, and deduplication after restart. Require Pytest API and database checks and an Android WorkManager device test.

## Phase 6 · Dashboard and portfolio demonstration

Build the admin dashboard and prepare a repeatable end-to-end demonstration with fictional data. Publish only approved assets and measured claims.

Acceptance criteria

- A reviewer can list three synced fictional submissions, inspect details and review flags, and see masked identifiers. An unauthorized client receives a denied API response. Verify loading, empty, and error states. Run the dashboard production build.
- Record one end-to-end run that begins offline with real spoken Kannada and ends with one authorized dashboard record for each of the three form categories after reconnection. Re-run Python and Android test suites.
- Publish methodology, sample counts, accuracy, timing, resource use, and duplicate counts from the runs that were actually performed. If reporting completion time, time five fictional walkthroughs and document operator, device, and comparison method. Retain attribution and model notices.
