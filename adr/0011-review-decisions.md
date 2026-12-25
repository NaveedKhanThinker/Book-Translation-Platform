# ADR 0011: Separate finding decisions from correction application

**Status:** Accepted for design; implementation pending.

## Context

The current HTML report shows scans, aligned text, reviewer findings, Urdu meaning impact, third opinions and metadata. Users need to accept, reject or amend suggestions, then apply one or many changes while preserving the original translation.

## Decision

Store an adjudication separately from applying text. Accept selects the reviewer wording; amend stores a user-edited replacement and rationale; reject leaves the text alone. Preview anchored before/after diffs, then apply selected accepted or amended findings. Apply changes transactionally per page to a new immutable version. Block stale, missing or overlapping edits for that page and report partial batch outcomes explicitly.

## Alternatives considered

- Applying immediately on Accept would make accidental clicks alter the edition.
- Rewriting an entire batch output would lose passage-level provenance and make conflicts difficult to resolve.

## Consequences

The UI needs selection, bulk decisions, a batch preview, conflict resolution and application history. Rejected or unresolved findings cannot be applied. Downstream outputs referencing an older source version are marked potentially stale, with selective regeneration offered separately.
