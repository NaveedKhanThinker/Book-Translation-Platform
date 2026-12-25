# ADR 0013: Benchmark-derived forecasts and cumulative cost ledger

**Status:** Accepted for design; implementation pending.

## Context

The user needs a full-book cost estimate after benchmarking, based on actual tokens consumed per page. They also need to see cost for each batch and an accumulating project total as provider results arrive. Provider output timing, token accounting and later invoice totals can differ.

## Decision

Preserve request-level usage as the billing fact and derive labeled per-page measurements for forecasting. Estimate each selected model, task, language, prompt, effort and chunk size from comparable benchmark usage, the remaining page mix and the verified batch price. Show success-path cost, uncertainty and failure/retry allowance separately. Write one idempotent ledger entry for each billable request-attempt component when usage arrives; include failures and retries. Aggregate by request, batch, launch group, stage and book. A portfolio view sums the same book-scoped entries only for projects the user may access; shared overhead stays separate. Keep pending estimated spend distinct from measured incurred spend and reconcile later invoice differences with new entries.

## Alternatives considered

- A flat price per page ignores model output length, page type, context and chunk size.
- Treating estimates as actual charges before provider usage arrives would mislead users.
- Recomputing historical charges using today's catalog price would erase reproducibility.

## Consequences

The UI streams ledger updates but displays a pending estimate while a provider withholds usage. Multi-page request tokens may be allocated across pages for projection but remain one request-level billing fact. Full request and response artifacts, raw usage, price snapshots and calculation versions support audit and correction.
