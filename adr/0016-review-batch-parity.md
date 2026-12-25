# ADR 0016: Review follows translation as a separate batch stage

**Status:** Accepted for design; implementation pending.

## Context

The pilot ran Carbon review after Opus translation. The new product must let a user trigger reviews for each translated batch with the same deliberate planning and launch controls used for translation, including one, selected or all planned batches.

## Decision

After validated translation output exists, expose **Plan review** on that translation batch. Default to one review batch per translation batch and target language, while allowing the user to adjust page/request grouping. Each review request references the exact validated candidate artifact version, page and language. The user selects model, effort, prompt, rubric, explanation language and budget, previews native provider batch requests, and launches one, selected or all frozen review batches. Review has its own provider IDs, status, request/response archive, usage ledger and manual retry. It may run while unrelated translation batches continue, but it never starts automatically from a translation result.

## Alternatives considered

- Automatic review on translation completion would spend money before the user sees the translation and review plan.
- Reusing the translation batch record for review would blur source/version lineage, separate costs and retry histories.

## Consequences

The Jobs UI needs a linked translation-to-review action and distinct stage filters. Multi-language translation outputs create separate selectable review plans by language. Failed or absent translation pages stay ineligible; corrected source versions require a new review decision or an explicit stale-result acknowledgement.
