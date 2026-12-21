"""Grounded answers over personal documents (Ф7.6).

The architect asks a question; the answer is generated **from the retrieved
marked chunks**, not from the model's own knowledge. Every sentence is then
attributed back to a chunk, so anything the model added on top of the documents
is marked `unsupported` and shown as unconfirmed instead of silently trusted.

This is the last step of the RAG track: Ф7.1 stores documents, Ф7.2 finds the
relevant chunks, Ф7.3/Ф7.4 verify the markers and the claims — Ф7.6 answers.
"""
from __future__ import annotations

from . import docs as docs_mod

PROMPT = """You answer questions about a system STRICTLY from the documents below.

Rules:
1. Use ONLY the numbered chunks. Do not add anything they do not say.
2. Cite the chunk you used for every sentence, as `[n]`.
3. If the documents do not answer the question, say so plainly.
4. Be concise: 1-4 sentences.

## Question
{query}
{graph}
## Document chunks
{chunks}
"""


def _graph_context(nodes: list[dict]) -> str:
    if not nodes:
        return ""
    lines = "\n".join(f"- {n.get('id')} ({n.get('type')}): {n.get('name')}" for n in nodes)
    return f"\n## Related graph nodes (from the architecture model)\n{lines}\n"


def build_prompt(query: str, chunks: list[dict], nodes: list[dict] | None = None) -> str:
    body = "\n\n".join(
        f"[{i}] {chunk.get('doc') or 'document'} (chunk {chunk.get('chunk')}):\n{chunk.get('text') or ''}"
        for i, chunk in enumerate(chunks or [], start=1))
    return PROMPT.format(query=str(query or "").strip(), chunks=body, graph=_graph_context(nodes or []))


def answer(cfg: dict, user: str, query: str, top: int = 5, graph: dict | None = None) -> dict:
    """Retrieve (GraphRAG), generate and verify. Raises ValueError when nothing matches."""
    question = str(query or "").strip()
    if not question:
        raise ValueError("a question is required")
    chunks = docs_mod.search(user, question, int(top or 5), graph=graph)
    if not chunks:
        raise ValueError("no documents match the question — upload the requirements first")

    # GraphRAG: the graph subgraph around the entities the question mentions, so the
    # answer is grounded in the architecture model, not only in prose chunks.
    entities: list[str] = []
    nodes: list[dict] = []
    if graph:
        entities = docs_mod.query_entities(question, graph)
        hood = docs_mod._neighborhood(graph, entities, 1)
        by_id = {n.get("id"): n for n in graph.get("nodes") or [] if isinstance(n, dict)}
        nodes = [{"id": i, "type": by_id[i].get("type"), "name": by_id[i].get("name")}
                 for i in sorted(hood) if i in by_id][:40]

    from agent.core import call_llm  # stdlib-only client, shared with the runner

    llm = dict((cfg or {}).get("llm") or {})
    message = call_llm(llm, [{"role": "user", "content": build_prompt(question, chunks, nodes)}])
    text = str(message.get("content") or "").strip()
    grounding = docs_mod.verify_grounding(text, chunks)
    return {
        "query": question,
        "answer": text,
        "chunks": chunks,
        "nodes": nodes,
        "entities": entities,
        "grounding": grounding,
        "model": llm.get("model"),
        "reasoning": message.get("reasoning"),
    }
