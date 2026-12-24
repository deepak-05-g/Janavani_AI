# Janavani AI project instructions

## Scope and workflow

- Read [the architecture](docs/ARCHITECTURE.md), [the development plan](docs/DEVELOPMENT_PLAN.md), and [the progress log](docs/PROGRESS.md) before changing a module.
- Implement only the phase or task the user authorizes. Preserve existing working code, public interfaces, and the original project brief. Ask before destructive operations or system-wide changes.
- Use small modules, descriptive names, and straightforward code. Keep model inference, form validation, persistence, and sync independently testable. Document changes to the shared contracts with their affected consumers.
- Keep dependency installations in module-local environments wherever possible. Pin and document compatible versions when each module is implemented. Use native Windows for Android and web work and WSL Ubuntu for model dependencies that are documented for Linux.

## Data handling and reliability

- Use fictional personal, identity, and banking values in development, tests, demos, and screenshots. Use only approved or consented audio recordings of fictional answers. Keep real identifiers and private recordings out of the workspace.
- Read secrets from local environment variables or platform secret storage. Keep tokens, signing keys, database passwords, and generated files out of Git. Keep browser-facing configuration public.
- Keep voice processing, field review, and draft saving available offline in the real Android workflow. Get explicit confirmation before a form enters the upload queue. Preserve typed numbers, units, and identifiers across conversion and review.
- Encrypt local form data and the outbox. Generate device keys at runtime and protect the SQLCipher passphrase with Android Keystore. Avoid recording sensitive values in logs, analytics, or crash reports.
- Save the confirmed form and its outbox entry in one transaction. Retry with the original idempotency key and payload until the server acknowledges the operation or returns an actionable permanent error. Enforce uniqueness and authorization on the server.

## Models, verification, and evidence

- Verify model IDs, language codes, licenses, dependency constraints, and runtime claims against official sources. Review and pin custom model code before executing it. Keep upstream attribution and license notices with redistributed components.
- Label mocks, fixtures, and fallbacks in code, UI, and test reports. Claim real offline support only after running the complete real inference pipeline on the target device with connectivity disabled.
- Run the relevant checks after each implementation and record the command, environment, and actual outcome in [the progress log](docs/PROGRESS.md). Use Pytest for Python and both local unit tests and device instrumentation for Android when those modules exist.
- Report actual outputs, accuracy, latency, and test results only. Record hardware, model revision, input set, and measurement method for benchmark claims. Update the progress log with completed work, remaining tasks, and blockers before ending the phase.
