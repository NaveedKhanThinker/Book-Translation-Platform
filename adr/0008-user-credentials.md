# ADR 0008: Encrypted workspace API credentials

**Status:** Accepted for design; implementation pending.

## Context

Users want to use their own provider accounts and keys. Keys must never appear in generated reports, frontend state after submission, logs or agent prompts.

## Decision

Provide workspace-scoped credential profiles in Settings for Anthropic, Gemini Developer API and OpenAI, with optional Vertex configuration. Encrypt secrets using a managed key service or Vault; store only references and masked fingerprints in application records. Verify access with a minimal provider request. Workers resolve secrets immediately before calls. Owners can replace or revoke profiles.

## Alternatives considered

- Keys in project `config.md` suit a local CLI but not a multi-user hosted application.
- Browser-only storage avoids server custody but cannot support durable background batches safely.

## Consequences

Secrets need lifecycle policies, audit events and strict authorization. A revoked key may pause pending jobs; users can select a replacement credential and resume or retry without changing prior attempt provenance.
