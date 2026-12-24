# Android App (`apps/android/`)

Kotlin + Jetpack Compose offline-first Android application supporting all three v1 form contracts (`agricultural_loan`, `bank_account`, `agricultural_insurance`) under `packages/contracts/forms/`.

## Key Features & Architecture

- **Form Engine (`Forms.kt`)**: Parses shared JSON Schemas, handles Kannada/English digits, units, dates (`YYYY-MM-DD`), addresses, survey numbers (`007/02A`), choice aliases, and generates Kannada confirmation read-backs (`ನೀವು ಹೇಳಿದ್ದು ... ಇದು ಸರಿಯೇ?`).
- **Voice & Translation (`Voice.kt`)**: Integrates Android on-device `SpeechRecognizer` (`kn-IN` offline extra), Android `TextToSpeech` (offline `kn` voice check), Android ICU Kannada-to-Latin transliteration for names/addresses, and ML Kit on-device Kannada→English translation for free-text fields (`loan_purpose`), with explicit `[Simulated Speech Samples]` and typed Kannada/English fallbacks when device speech engines are absent.
- **Encrypted Storage (`Storage.kt`)**: Room + SQLCipher (`4.9.0`) with a 256-bit random passphrase wrapped by an `AndroidKeyStore` AES-GCM key (`janavani.wrap.v1`), stored in `noBackupFilesDir`, `allowBackup="false"`, and `data_extraction_rules.xml` exclusions. Drafts auto-save and survive process restarts; confirmation clears the draft, saves the snapshot, and enqueues an outbox row inside one database transaction.
- **Resilient Sync (`Sync.kt`)**: WorkManager (`OneTimeWorkRequest` + 15-minute `Reconcile` periodic job) constrained to `NetworkType.CONNECTED` uploads over HTTPS (with local debug exceptions in `dev_network.xml`) using `Idempotency-Key` matching `submission_id`, exponential backoff on transient failures, auth/conflict pause states, and atomic receipt + payload cleanup.

## Build and Test (Windows PowerShell)

```powershell
cd apps\android
.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug :app:assembleDebugAndroidTest
```

Run instrumentation tests against a running emulator or attached device:

```powershell
.\gradlew.bat :app:connectedDebugAndroidTest
```

Output debug APK: `apps/android/app/build/outputs/apk/debug/app-debug.apk`.

For the separate ONNX Runtime MMS-TTS PoC, see [mobile-ai-poc/README.md](mobile-ai-poc/README.md) and [../../docs/MOBILE_AI_FEASIBILITY.md](../../docs/MOBILE_AI_FEASIBILITY.md).
