# AXIOM V4 — Go 1.22 to Go 1.23 source audit

**Audit date:** 2027-01-02  
**Scope:** Four source-disjoint episodes in the Go 1.22-to-1.23 release-notes group.  
**Purpose:** Record primary-source traceability and wording checks for the new Go seed.  
**Status:** First-pass source review; all relation labels remain `ai_assisted_provisional`. This is not independent annotation or gold-label adjudication.

## Source set

- Go 1.22 Release Notes: https://go.dev/doc/go1.22
- Go 1.23 Release Notes: https://go.dev/doc/go1.23
- Go documentation license information: https://go.dev/doc/license

## Episode review

| Episode | Source locator | First-pass finding |
|---|---|---|
| `go123-pgo-build-overhead-reduction-001` | Go 1.23 Release Notes, Compiler, Profile Guided Optimization | The notes explicitly contrast prior 100%+ build-time overhead on large builds with expected single-digit overhead in Go 1.23. FACTUAL_MODIFICATION is plausible. The latter is an expectation, not a universal measured guarantee. |
| `go123-range-over-function-language-status-001` | Go 1.22 Release Notes, Changes to the language; Go 1.23 Release Notes, Changes to the language | Go 1.22 describes range-over-function as a preview enabled with GOEXPERIMENT=rangefunc. Go 1.23 accepts iterator functions as range expressions. FACTUAL_MODIFICATION is plausible. The current wording deliberately avoids implying generic type aliases are also fully supported. |
| `go123-unstopped-timer-garbage-collection-001` | Go 1.23 Release Notes, Standard library, Timer changes | The notes explicitly state that unreferenced timers/tickers become eligible for garbage collection immediately, contrasting earlier Timer and Ticker behavior. FACTUAL_MODIFICATION is plausible. |
| `go123-timer-channel-buffering-semantics-001` | Go 1.23 Release Notes, Standard library, Timer changes | The notes explicitly change timer channels from one-element buffered to unbuffered and state the no-stale-values guarantee after Reset/Stop. QUALIFICATION is provisional; a reviewer may reasonably prefer FACTUAL_MODIFICATION because capacity and delivery semantics change. |

## Integrity and limits

- Claims are paraphrased; source URLs and section locators are retained in each episode.
- Go 1.22 and Go 1.23 release notes are official primary sources.
- The Go documentation license and any source-specific notices must be followed before redistribution.
- This review checks whether the paraphrases are supported by the cited documentation. It does not independently validate the relation taxonomy.
- The four labels are AI-assisted provisional labels. Do not call them independent gold, use them to tune the method, or treat this first-pass source review as independent adjudication.
- The Go group is source-disjoint from the existing OpenSSL, IETF HTTP caching and PostgreSQL groups by primary publisher and release-note corpus. It remains one source group and should not be counted as four independent source families.

## Audit decision

The four episodes are traceable to the cited Go release notes at the stated section level in this first-pass review. Keep the labels provisional pending a blind, distinct-model-family review. The timer-channel relation deserves particular adjudication because QUALIFICATION versus FACTUAL_MODIFICATION is debatable.
