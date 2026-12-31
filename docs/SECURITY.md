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

## Additional V2 considerations

- Semantic claim extraction uses the configured external OpenAI-compatible LLM endpoint when ANSWERPATCH_CLAIM_EXTRACTION_MODE=semantic. The answer text and question are sent to that provider. Use this mode only where the provider's data-handling terms are acceptable for the document content.
- NLI inference runs locally through Transformers when ANSWERPATCH_NLI_MODEL is configured. The model may be downloaded from the configured Hugging Face source on first use; pin and review the model revision for controlled deployments.
- V2 audit hashes detect changes to retained event rows, but an administrator able to replace the entire database and recompute the chain can defeat this control. Export and protect audit checkpoints externally for stronger assurance.
- NLI thresholds and calibration are application configuration, not a substitute for human review or domain-specific validation.


## V3 deployment boundary

The V3-only Compose profile sets `ANSWERPATCH_V3_ONLY=true`, which returns 404 for legacy unauthenticated V1/V2 HTTP routes. The V3 API uses PostgreSQL and bearer sessions; DOCX ingestion validates ZIP member paths, duplicate names, encryption flags, member counts, expanded size and compression ratios before parsing; PDF page count and file-size limits are enforced. The legacy V1/V2 CLI and Streamlit UI still use SQLite and are not multi-tenant. Do not expose those legacy interfaces in a multi-user deployment. The default Compose API bind is loopback-only. V3 document parsing runs in a disposable spawned process with a hard wall-clock deadline; POSIX deployments additionally enforce CPU, address-space and file-descriptor limits inside the child. This is not a complete sandbox: the parser shares the API container's OS identity, filesystem and network namespace. Restrict the container and use a dedicated no-network parser service for stronger isolation. Add TLS, a trusted reverse proxy, rate limiting, monitoring and managed backups before remote/public exposure. See [V3 deployment](V3_DEPLOYMENT.md) and [V3 operations](V3_OPERATIONS.md).
