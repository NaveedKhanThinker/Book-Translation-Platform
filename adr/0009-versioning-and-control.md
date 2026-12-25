# ADR 0009: Immutable provenance and explicit paid operations

**Status:** Accepted for design; implementation pending.

## Context

The pilot intentionally separates planning, paid batch submission, review and retry. Historical model output, costs and scholarly decisions must remain inspectable after corrections or new runs.

## Decision

Freeze prompt, rubric, model configuration, price estimate, page scope and request boundaries before a paid run. Default to explicit user submission for benchmark, translation, review, localization and retry. One user action may authorize one, selected or all displayed frozen batches under a concurrency and spend ceiling; this does not authorize future batches or retries. Preserve every provider attempt, full sanitized request and response, validated artifact, usage record and content version; corrections create new versions. Allow narrowly scoped project automation only when a user configures a budget and policy.

## Alternatives considered

- Automatically chaining every stage would reduce clicks but risk unplanned spend and propagation of flawed source text.
- Overwriting outputs would obscure benchmark comparison and make corrections hard to audit.

## Consequences

The UI needs clear pending-action queues and estimated spend before submission. Idempotency keys and attempt lineage prevent accidental double charging. Downstream translations are marked stale when their source version changes; regeneration is a deliberate action.
