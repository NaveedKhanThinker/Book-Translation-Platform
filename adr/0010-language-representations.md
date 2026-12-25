# ADR 0010: Independent languages and representations

**Status:** Accepted for design; implementation pending.

## Context

One book can have an Ottoman Arabic-script source, Latin transliteration, modern Turkish rendering, Urdu relay and other target languages. The language used to explain a review finding may differ from the language of the text under review.

## Decision

Model source language, script, representation type, target language, review explanation language and UI locale separately. Use BCP 47 language/script identifiers where possible and explicit representation metadata. Define each production stage as a versioned dependency in a directed acyclic graph; align outputs to stable page and block IDs.

## Alternatives considered

- A fixed three-column schema would reproduce this pilot but not generalize to other books or direct translations.
- Treating review language as the target language would prevent Urdu explanations of Turkish findings.

## Consequences

Interfaces need per-column direction and font choices. Adding a localized explanation should not rerun the underlying semantic review. Direct and relay outputs remain distinct candidates with their own evidence and cost lineage.
