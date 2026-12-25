# ADR 0005: Temporal for durable batch execution

**Status:** Accepted for design; implementation pending.

## Context

Provider batch jobs can take hours. A browser may close, workers may restart, and provider polling or result retrieval can fail. Retrying a failed request must preserve successful attempts and avoid duplicate paid submissions.

## Decision

Use Temporal for execution state: native provider batch submission, provider polling, retrieval, validation and explicit retry workflows. Activities perform provider I/O; workflow IDs and application idempotency keys tie execution to database run and request records. A launch-group workflow may submit one, selected or all frozen planned batches under a user-approved concurrency and spend ceiling. User approval signals authorize paid steps when the project is in manual mode.

## Alternatives considered

- Cron plus database flags is simpler initially but requires custom recovery, deduplication and long-running state handling.
- Application services handle semantic tasks directly through the shared LLM gateway.

## Consequences

Temporal adds operating cost and a second persistence system. Workflow code must be deterministic and versioned. The application database remains authoritative for book content, decisions and cost; Temporal history is execution evidence.
