# ADR 0001: Next.js and TypeScript web client

**Status:** Accepted for design; implementation pending.

## Context

Users need a full browser workflow: page thumbnails and scans, benchmark matrices, job monitoring, multilingual aligned text, and interactive review decisions. Some text runs right-to-left while the surrounding interface may not.

## Decision

Use Next.js, React and TypeScript for the web client. Use PDF.js for source viewing, accessible component primitives and data tables for dense comparisons. Keep job and content state authoritative in the API; the client owns only presentation and unsaved edits.

## Alternatives considered

- A server-rendered Python UI would share the backend language but be less suited to the highly interactive review workspace.
- A desktop application would complicate multi-user access and deployment.

## Consequences

The team maintains a TypeScript frontend alongside Python services. Every screen needs explicit RTL/LTR handling, keyboard support and reconnect behavior for long jobs. UI state must not pretend a provider batch has completed before backend validation.
