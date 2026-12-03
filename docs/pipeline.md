# Assistant pipeline (LangGraph)

Generated from [`backend/agents/pipeline.py`](../backend/agents/pipeline.py) by `python -m scripts.pipeline_diagram`. Dotted arrows are conditional: each node picks the next one.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	guard(guard)
	interpret(interpret)
	match(match)
	retrieve(retrieve)
	compose(compose)
	verify(verify)
	respond(respond)
	__end__([<p>__end__</p>]):::last
	__start__ --> guard;
	compose -.-> respond;
	compose -.-> verify;
	guard -.-> interpret;
	guard -.-> respond;
	interpret -.-> match;
	interpret -.-> respond;
	match -.-> respond;
	match -.-> retrieve;
	retrieve -.-> compose;
	retrieve -.-> respond;
	verify -.-> compose;
	verify -.-> respond;
	respond --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

| Node | Agent | On success | If it fails |
|---|---|---|---|
| `guard` | Guardrails (rules, no model call) | Declines legal advice, approval odds, deception and prompt injection, or passes the message on | Lets the message through (a broken guard must not block users); the model prompts repeat the same rules |
| `interpret` | Interpretation agent (Claude) | Profile fields, a standalone question, or a clarifying question when a follow-up can't be resolved | Reply suggests the structured form |
| `match` | Clarifier + Sprint 3 matcher | Asks for the one missing field, or saves the profile and matches it | Reply suggests the structured form |
| `retrieve` | Retrieval agent (pgvector) | Relevant chunks above the threshold, or none | "Can't search the official sources right now" |
| `compose` | Composition agent (Claude) | A cited draft; no model call when nothing was retrieved | The relevant official links only, no generated text |
| `verify` | Verification agent (numbers check + Claude) | Passes the draft unchanged; on failure sends it back to `compose` once with the unsupported claims | The relevant official links only ("couldn't verify") |
| `respond` | - | Assembles the reply | - |

Every node is timed and traced under the session ID (see [`agents/tracing.py`](../backend/agents/tracing.py)).
