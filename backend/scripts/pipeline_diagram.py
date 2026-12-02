"""Write docs/pipeline.md from the LangGraph graph in agents/pipeline.py.

Usage (from backend/):  python -m scripts.pipeline_diagram
tests/test_pipeline.py fails if the doc no longer matches the graph.
"""
from pathlib import Path

from agents.pipeline import GRAPH

DOC = Path(__file__).resolve().parents[2] / "docs" / "pipeline.md"

INTRO = """# Assistant pipeline (LangGraph)

Generated from [`backend/agents/pipeline.py`](../backend/agents/pipeline.py) by `python -m scripts.pipeline_diagram`. Dotted arrows are conditional: each node picks the next one.

```mermaid
{mermaid}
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
"""


def main() -> None:
    DOC.write_text(INTRO.format(mermaid=GRAPH.get_graph().draw_mermaid().strip()), encoding="utf-8")
    print(f"Wrote {DOC}")


if __name__ == "__main__":
    main()
