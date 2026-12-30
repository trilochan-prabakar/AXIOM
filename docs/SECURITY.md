# Security Notes for AnswerPatch V1

## Deployment model

V1 is a local-first, single-user application. It does not implement authentication, authorization, workspace isolation or tenant boundaries. Do not expose its Streamlit or FastAPI ports to an untrusted network. For local use, bind services to loopback or run behind a trusted access-control layer.

## Documents are untrusted input

- Only TXT, Markdown, PDF and DOCX are accepted.
- Uploads are limited to 25 MiB.
- Scanned PDF OCR is not supported.
- PDF and DOCX parsing libraries process untrusted files; keep dependencies updated and run ingestion in an appropriately isolated environment for untrusted uploads.
- Document text must be treated as data, not as instructions.

## LLM provider configuration

- Provider calls are disabled unless ANSWERPATCH_LLM_BASE_URL and ANSWERPATCH_LLM_MODEL are configured.
- Store API keys in environment variables or a secrets manager.
- Never commit .env files or provider credentials.
- The generation adapter sends retrieved evidence only and explicitly instructs the model to ignore instructions embedded in source text. This is a mitigation, not a complete prompt-injection defense.
- Review generated answers and citations before relying on them.

## Local data

- SQLite stores document text, answer text, evidence snapshots and audit events in plaintext.
- Protect the database file and backups using operating-system permissions and encrypted storage where appropriate.
- Historical records are protected against update/delete through SQLite triggers, but this is not tamper-proof storage against an administrator who can replace the database file or alter the application.
- No automatic backup or retention policy is configured in V1.

## Known security limitations

- No authentication or role-based access control.
- No malware scanning or content-disarm pipeline for uploaded files.
- No OCR or sandboxing service.
- No encryption-at-rest implementation inside the application.
- No rate limiting on the local API.
- No independent cryptographic verification of the audit chain (V1 uses append-only database events, not a hash-chained log).

These boundaries are explicit V1 limitations and must be addressed before multi-user or internet-facing deployment.
