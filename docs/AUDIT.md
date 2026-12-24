# Repository audit and delivery plan · 24 December 2026

The initial Windows checkout contained 86 untracked files, no commits, no branches with history and no remote. Fetch and ls-remote found no refs at the requested public origin. Preserve that baseline in the first commit. Use a project-local placeholder author for commits because no Git author was configured. Publishing requires write access.

The brief SHA-256 is C3F5D585F04D09FC54856433E782F20B4F7D2551EADA65D25C1571C511435546. The existing desktop test suite uses doubles unless real integrations are opted in. The loan schema, guarded model loaders, local WAV handling, typed number and unit parsing, explicit confirmation, translation benchmark and isolated Java ONNX sample are reusable. The assistant defaults to an unavailable Indic-TTS stack, while the working MMS adapter is separate. Translation runs for structured answers even where transliteration is safer. Dates and addresses lack field rules. Several service and app directories contain responsibility notes only.

## Delivery order and acceptance

Use the original [measurement plan](DEVELOPMENT_PLAN.md) for the quantitative gates. This table maps the requested phases to verifiable deliverables.

| Phase | Check before declaring success |
| --- | --- |
| 1 | Integrate the local MMS model, reject poor inputs, verify actual WAV output and test correction. Report gated ASR, 50 recordings, semantic translation review and listening tests separately. |
| 2 | Load all three versioned schemas, validate fictional complete submissions and reject invalid dates, changed identifiers and missing confirmations. |
| 3 | Build a native APK, run JVM checks and test offline speech, correction and preview on a phone. |
| 4 | Instrument encrypted draft recovery, atomic queueing, receipt cleanup and retry on Android. |
| 5 | Run migrations and API tests on PostgreSQL including ten concurrent retries, a conflicting replay, access control, masking and review history. |
| 6 | Test sign-in, filters, pages, detail, review and print export against a live API. Build the frontend. |
| 7 | Rerun all suites, list skips by reason and keep measured model results separate from fixture tests. |
| 8 | Supply Windows/WSL setup, model steps, local deployment, CI, screenshots from actual runs and a repeatable walkthrough. |
| 9 | Fetch before pushing, preserve any new history, compare the published SHA with local HEAD. |

## Initial blockers

The two pinned AI4Bharat config URLs returned HTTP 401 GatedRepo. There was no approved recording. The local MMS snapshot and WSL environments were present. Docker Desktop had a PostgreSQL 17 image. Android SDK and Gradle were absent. GitHub reported no push permission for the current account.
