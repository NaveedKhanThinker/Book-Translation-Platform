# ADR 0015: One book project, one cost boundary

**Status:** Accepted for design; implementation pending.

## Context

The user wants a separate project for every book, isolated processing costs for each, and a total across all projects. A provider key and model catalog may be shared, so neither can define the cost boundary.

## Decision

Treat each `books` record as one book project containing its source editions, benchmarks, workflows, batches, artifacts, reviews and budgets. Every LLM attempt and cost-ledger entry has an enforced book-project owner. Calculate a book total from its entries; calculate a portfolio total by summing the same entries across projects the signed-in user may view. Display each project and the portfolio subtotal in the Library. Record shared catalog-maintenance cost as explicit overhead, outside individual books, until assigned by a deliberate policy.

## Alternatives considered

- Grouping cost only by API key would mix unrelated books using the same credential.
- Storing an independent mutable portfolio total would drift from project ledgers and complicate reconciliation.

## Consequences

Runs and artifacts cannot move between books without an explicit audited import or copy. Portfolio queries must honor workspace authorization and reporting-currency conversion. Archiving a project hides it from the active list but preserves its historical charges and audit trail.
