# ADR 0007: Provider adapters and versioned model catalog

**Status:** Accepted for design; implementation pending.

## Context

Anthropic, Google Gemini and OpenAI expose different models, batch formats, token accounting, reasoning controls and prices. Names and rates change; historical cost calculations must remain reproducible.

## Decision

Implement provider adapters behind a normalized task contract while preserving provider-specific parameters. Benchmark, translation and model-based review require a compatible native provider batch API; the model picker excludes unsupported combinations. Persist exact model IDs, batch capabilities, availability checks and effective-dated batch price components. A scheduled catalog updater checks official sources, proposes changes and records citations and verification state. Pricing snapshots are frozen with every plan and usage record.

## Alternatives considered

- Hardcoded model lists and rates would become stale and distort estimates.
- One universal request shape that hides provider differences would silently lose features or misrepresent reasoning effort.

## Consequences

The model picker filters by task capabilities and user credential access. Google AI Studio and Gemini Developer API are one provider connection; Vertex AI can be a distinct optional connection. Unverified catalog changes are visible but cannot silently rewrite an approved estimate.
