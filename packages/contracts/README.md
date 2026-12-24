# Shared v1 contract

Each JSON Schema in forms/ supplies the question order, required fields, Kannada questions, English labels, types, limits, aliases, and extractor IDs. The Python engine, Kotlin app and API use the same files. The reviewer dashboard reads them through GET /v1/forms. Add a new file and version for a breaking change and retain the previous schema for outstanding drafts.

Each question starts empty. Valid input creates a proposal. Rejection or editing removes confirmation. Confirmation saves the normalized typed value. Dates are Gregorian YYYY-MM-DD, year first, and cannot be in the future. Addresses preserve leading digits. Currency amounts are integer INR. Survey numbers are strings. Quantities and units stay separate.

[Three fictional requests](../../fixtures/submissions.json) illustrate POST /v1/submissions. Send the UUID as both submission_id and Idempotency-Key. confirmed_fields must cover exactly all submitted fields. review_flags is a subset of those keys. The separate final_confirmed flag must be true. Never send audio or transcripts. Acknowledgements contain submission_id and received_at. The same authenticated submitter, UUID and payload yield the original receipt. Changes under a used key produce 409.
