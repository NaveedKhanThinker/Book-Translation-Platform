# ADR 0006: LangGraph for bounded agent tasks

**Status:** Superseded / removed.

## Decision

LangGraph is not used in this project. Semantic tasks (such as catalog refresh and secondary-language translation) are implemented directly as simple, bounded Python application services calling the shared LLM gateway (`app/llm_gateway.py`) over standard HTTPS with no agent framework or provider SDK dependency.
