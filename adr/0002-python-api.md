# ADR 0002: FastAPI Python backend

**Status:** Accepted for design; implementation pending.

## Context

The current benchmark, batch, validation, cost and HTML generation code is Python. The new UI needs typed APIs, validation and reusable domain services without discarding tested pilot logic.

## Decision

Use FastAPI with Pydantic contracts, SQLAlchemy and Alembic migrations. Split code by book ingestion, benchmarking, provider execution, review, pricing, prompts and exports. Extract reusable logic from the current scripts into these modules; keep the existing CLI as a migration/reference path until parity is proven.

## Alternatives considered

- Rewriting everything in TypeScript would lose direct reuse of the current pipeline.
- A single monolithic endpoint layer would make provider and review rules hard to test or evolve.

## Consequences

Version API contracts and validate inputs at service boundaries. Workers and the API share domain code but have separate processes and permissions. No paid provider call should run inside a synchronous web request.
