# ADR 0012: Native batch APIs for core model work

**Status:** Accepted for design; implementation pending.

## Context

Benchmark candidate generation, production translation and model-based review can be large, long-running and costly. The operator wants the provider's batch API for all three, and wants to launch batches individually or as an explicitly selected set.

## Decision

Require a compatible **native provider batch API** for these three task types, including benchmark judges, model-based third opinions and review-explanation localization. Even a one-finding review is submitted as a batch. Plan provider-specific request groups before submission. Exclude a model/task combination if its adapter cannot submit and retrieve it through a native batch endpoint; never silently switch to synchronous requests. The UI supports Run this batch, Run selected batches and Run all planned batches. A group authorization freezes exact batch IDs, scope, model settings, concurrency and maximum spend. Retries are separately planned and approved.

## Alternatives considered

- Synchronous fallback would violate the intended pricing and operational model.
- Automatically chaining all future stages would authorize work whose content and cost the user has not yet seen.

## Consequences

Some otherwise useful models cannot be used for these stages until their provider exposes compatible batch support. A provider may release results only when its batch completes, so the UI must label in-flight costs as estimates. Temporal manages each provider batch independently and stops launching queued batches at the approved ceiling.
