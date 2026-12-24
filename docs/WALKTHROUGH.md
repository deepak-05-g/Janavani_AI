# Janavani AI Demonstration Walkthrough

This guide explains how to run the complete offline-first Kannada voice-assisted form filling demonstration using fictional data and a simulated institution.

## 1. Prerequisites

- **Windows 11/10 x64**: Python 3.13+, Node.js 22+, Docker Desktop (running), Java 17+ / project-local Android SDK under `artifacts/android/` (or Android Studio).
- **Ubuntu WSL 2**: Managed Python 3.11 environments under `~/.cache/janavani-ai/` (`asr-venv`, `translation-venv`) with local `facebook/mms-tts-kan` snapshot (`~/.cache/janavani-ai/tts-hub`).

## 2. Desktop AI Pipeline (WSL Ubuntu)

Run unit tests and deterministic evaluations offline:

```bash
export HF_HUB_OFFLINE=1
~/.cache/janavani-ai/asr-venv/bin/python -m pytest -q -rs tests
~/.cache/janavani-ai/asr-venv/bin/python ml/evaluate.py --include-mms
```

Run the interactive CLI walkthrough (use `--simulate` when gated ASR/translation weights are not yet provisioned, or omit `--simulate` after provisioning reviewed checkpoints):

```bash
~/.cache/janavani-ai/asr-venv/bin/python -m ai_engine.pipeline assist --play-audio --simulate
```

### Provisioning gated AI4Bharat checkpoints (optional real speech/translation)

1. Accept license terms on Hugging Face for:
   - `ai4bharat/indic-conformer-600m-multilingual` (revision `2a77d305038dfc502fd9464e7d028b90381976cb`)
   - `ai4bharat/indictrans2-indic-en-dist-200M` (revision `d66a2122ad6d28184f3dc3797b652bd80ae3f65f`)
2. Follow [ai_engine/asr/README.md](../ai_engine/asr/README.md) and [ai_engine/translation/README.md](../ai_engine/translation/README.md) to download, inspect, record review checksums, and run with `HF_HUB_OFFLINE=1`.

## 3. Backend API + PostgreSQL + Admin Dashboard (Docker Compose)

Start the full stack:

```powershell
docker compose -f infra/docker-compose.yml up -d --build
```

- **OpenAPI Docs**: `http://localhost:8000/docs`
- **Admin Reviewer Dashboard**: `http://localhost:5173`
- **Development demo accounts** (seeded only when `JANAVANI_ENV != production` and `JANAVANI_SEED_DEMO_USERS=true`):
  - Submitter (Android sync): `submitter@janavani.demo` / password from `JANAVANI_DEMO_SUBMITTER_PASSWORD` (`demo-submitter-pass` in local dev Compose)
  - Reviewer (Admin Dashboard): `reviewer@janavani.demo` / password from `JANAVANI_DEMO_REVIEWER_PASSWORD` (`demo-reviewer-pass` in local dev Compose)

## 4. Android App Walkthrough

1. Build the debug APK (`apps/android/`):
   ```powershell
   cd apps\android
   .\gradlew.bat :app:assembleDebug :app:testDebugUnitTest
   ```
   Output APK: `apps/android/app/build/outputs/apk/debug/app-debug.apk`.
2. Install on an Android emulator or physical ARM64 device (`adb install -r app/build/outputs/apk/debug/app-debug.apk`).
3. **Airplane mode test**:
   - Enable Airplane Mode on the phone/emulator.
   - Select **Agricultural loan application**, **Bank account application**, or **Agricultural insurance application**.
   - Answer fields using on-device Kannada speech (when available), clearly labeled `[Simulated Speech Samples]`, quick choice chips, or typed Kannada/English fallback.
   - Tap **Validate & Propose**, verify the English value and Kannada read-back (`ನೀವು ಹೇಳಿದ್ದು ... ಇದು ಸರಿಯೇ?`), then tap **Confirm Field** (or **Correct** to revise).
   - Restart the app mid-form and confirm the saved encrypted draft resumes cleanly.
   - Complete all fields, review the final preview, and tap **Queue Completed Form for Sync** to atomically persist the SQLCipher snapshot + outbox row with an idempotency UUID.
4. **Reconnect and verify sync**:
   - Open Settings (gear icon) and configure API URL (`http://10.0.2.2:8000` on emulator, or HTTPS host on phone) and sign in with the submitter account.
   - Disable Airplane Mode. WorkManager uploads the queued payload, receives a server receipt (`submission_id`, `received_at`), saves the receipt, and removes the local snapshot and pending entry in one transaction.
5. **Reviewer verification**:
   - Sign into the Admin Dashboard at `http://localhost:5173`.
   - Confirm the synced submission appears with `survey_number` masked (`••••2A`), flagged fields highlighted, and audit events logged without raw sensitive values.
   - Approve or request correction with notes, and test **Print / PDF** export.
