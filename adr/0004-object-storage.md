# ADR 0004: Object storage for files

**Status:** Accepted for design; implementation pending.

## Context

Books, page images, raw provider payloads, validated JSON and exports can be large and must remain reproducible. Database backups should not be dominated by binary files.

## Decision

Use S3-compatible object storage, with MinIO for local development and a managed equivalent in hosted environments. PostgreSQL stores stable object keys, content hashes, sizes, media types, source lineage and access policy. Use short-lived scoped links for browser access.

## Alternatives considered

- Database blobs simplify a small prototype but complicate large backup and file delivery.
- Files on an API server's disk would not survive scaling or replacement of that server.

## Consequences

Uploads, object writes and database commits need reconciliation for partial failure. Never expose raw bucket credentials to the browser. Retention policies must preserve evidence used by decisions and published editions.
