# Architecture decision records

These records describe the choices in the [platform architecture](../architecture.md). **Accepted for design** means the choice defines the proposed system; it does not imply that the platform is implemented.

| ADR | Decision |
|---|---|
| [0001](0001-web-client.md) | Next.js and TypeScript web client |
| [0002](0002-python-api.md) | FastAPI Python backend and domain modules |
| [0003](0003-postgresql.md) | PostgreSQL as the application source of truth |
| [0004](0004-object-storage.md) | Object storage for source and generated files |
| [0005](0005-temporal.md) | Temporal for durable batch execution |
| [0006](0006-langgraph.md) | ~~LangGraph for bounded agent tasks~~ (Superseded — removed) |
| [0007](0007-provider-catalog.md) | Provider adapters and versioned model catalog |
| [0008](0008-user-credentials.md) | Encrypted, workspace-scoped user API credentials |
| [0009](0009-versioning-and-control.md) | Immutable provenance and explicit paid operations |
| [0010](0010-language-representations.md) | Independent language and representation configuration |
| [0011](0011-review-decisions.md) | Separate review decisions from correction application |
| [0012](0012-native-batch-execution.md) | Native batch APIs for benchmark, translation and review |
| [0013](0013-benchmark-cost-ledger.md) | Benchmark-derived forecasts and cumulative incurred cost |
| [0014](0014-llm-artifact-archive.md) | Full LLM I/O archive on block storage |
| [0015](0015-book-project-costs.md) | One book per project and isolated cost ledgers with portfolio totals |
| [0016](0016-review-batch-parity.md) | Review batches planned and launched after translation batches |

Create a new ADR when an architectural choice changes; retain the superseded record and link the replacement.
