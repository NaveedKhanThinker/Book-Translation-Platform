# ADR 0014: Full LLM I/O archive independent of agent checkpoints

**Status:** Accepted for design; implementation pending.

## Context

The project requires full request and response capture for every LLM call, including native provider batches. A mounted block volume has different sharing and recovery properties from object storage.

## Decision

All model calls pass through an application LLM gateway. It saves the compiled request before submission and the raw response or error after retrieval, including provider batch input, output and error files. A dedicated `ArtifactStore` writes immutable files to an encrypted, persistent block-backed volume in the initial deployment. A single artifact-writer service exposes this volume to API and worker processes; an S3-compatible backend can replace it in a distributed deployment without changing request lineage. PostgreSQL stores artifact references, hashes, lengths, access scope, attempt IDs and retention metadata. Temporal persists only workflow state and artifact references.

## Alternatives considered

- Relying on workflow checkpoints alone would miss provider-native batch files and make archival depend on checkpoint retention and serialization.
- Writing directly to each worker's local disk would scatter evidence and risk loss on replacement.
- Object storage is the simpler shared backend at scale and remains supported; a block volume satisfies the specified initial archive target.

## Consequences

The artifact writer is a critical service and needs backups, encryption, capacity monitoring and recovery testing. The gateway must redact secrets and transport headers without altering the model payload needed for audit. Failed calls and agent intermediate calls are logged, not only validated final output. A provider that has not yet released its batch response is marked pending; it is never represented as a captured response.
