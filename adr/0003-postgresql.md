# ADR 0003: PostgreSQL as source of truth

**Status:** Accepted for design; implementation pending.

## Context

Findings must reference exact pages, source blocks, model attempts, content versions and decisions. Batch correction requires cross-record checks and transactions. Model-specific output still has variable metadata.

## Decision

Use PostgreSQL for operational records, relationships, audit events and cost ledgers. Use relational keys and constraints for provenance, JSONB for bounded provider-specific metadata, and row-level policies as defense in depth for workspace isolation. Temporal retains execution history separately.

## Alternatives considered

- MongoDB handles flexible documents well but would push many joins, referential checks and correction transactions into application logic.
- A document database remains possible later for a distinct read-heavy use case, but is not the authority for decisions and versions.

## Consequences

Schema migrations and careful indexing are required. Large raw responses and scans belong in object storage with database references. Store money as decimal values and preserve the price snapshot used for each estimate and charge.
