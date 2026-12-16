"""
app/rag/vector_store.py
ChromaDB vector store interface.

Build strategy:
  - On first startup (empty collection) → index all documents.
  - If the number of documents on disk differs from the stored count → reindex.
  - Explicit force_reindex=True → always reindex.

This prevents duplicate entries and stale embeddings.
"""
from pathlib import Path
from typing import Dict, List

import chromadb

from app.rag.embedder import create_embeddings
from app.rag.loader import load_documents
from app.core.config import get_settings

CHROMA_PERSIST_PATH = Path(__file__).resolve().parents[2] / ".chromadb"

# Module-level persistent client
_client = chromadb.PersistentClient(path=str(CHROMA_PERSIST_PATH))


def get_collection():
    return _client.get_or_create_collection(name=get_settings().chroma_collection_name)


def build_collection(force_reindex: bool = False):
    """
    Index medical documents into ChromaDB.
    Safe to call on every startup — only reindexes when needed.
    """
    collection_name = get_settings().chroma_collection_name
    collection = get_collection()

    # Load source documents to know how many chunks we expect
    chunks = load_documents()
    expected = len(chunks)

    try:
        stored = collection.count()
    except Exception:
        stored = 0

    needs_index = force_reindex or stored == 0 or stored != expected

    if not needs_index:
        print(f"[RAG VectorStore] Collection '{collection_name}' already has {stored} chunks — skipping reindex.")
        return collection

    # Wipe and rebuild
    print(f"[RAG VectorStore] Rebuilding collection '{collection_name}' "
          f"(stored={stored}, expected={expected}, force={force_reindex})")
    try:
        _client.delete_collection(name=collection_name)
    except Exception:
        pass
    collection = _client.get_or_create_collection(name=collection_name)

    if not chunks:
        print("[RAG VectorStore] No documents to index.")
        return collection

    ids        = [c["id"]     for c in chunks]
    metadatas  = [{"source": c["source"]} for c in chunks]
    documents  = [c["text"]   for c in chunks]

    print(f"[RAG VectorStore] Generating embeddings for {len(documents)} chunks…")
    embeddings = create_embeddings(documents)
    print(f"[RAG VectorStore] Embedding dimension: {len(embeddings[0]) if embeddings else 0}")

    collection.add(
        ids=ids,
        metadatas=metadatas,
        documents=documents,
        embeddings=embeddings,
    )
    print(f"[RAG VectorStore] Indexed {collection.count()} chunks successfully.")
    return collection


def query_similar_chunks(query: str, top_k: int = 3) -> List[Dict[str, object]]:
    """
    Retrieve the top_k most relevant chunks for the given query.
    Returns empty list on any error — never raises.
    """
    if not query or not query.strip():
        return []

    try:
        collection = build_collection()
        stored = collection.count()
        if stored == 0:
            print("[RAG VectorStore] Collection is empty — no results.")
            return []

        actual_k = min(top_k, stored)
        query_embedding = create_embeddings([query.strip()])[0]

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=actual_k,
            include=["documents", "metadatas", "distances"],
        )

        ids        = results.get("ids",       [[]])[0]
        documents  = results.get("documents", [[]])[0]
        metadatas  = results.get("metadatas", [[]])[0]
        distances  = results.get("distances", [[]])[0]

        output = []
        for idx, (id_val, doc, meta, dist) in enumerate(
            zip(ids, documents, metadatas, distances)
        ):
            score = round(max(0.0, 1.0 - float(dist)), 4) if dist is not None else 0.0
            output.append({
                "id":     id_val if id_val else f"result_{idx}",
                "source": meta.get("source", "unknown") if isinstance(meta, dict) else "unknown",
                "text":   doc,
                "score":  score,
            })

        print(f"[RAG VectorStore] Query returned {len(output)} chunks "
              f"(scores: {[o['score'] for o in output]})")
        return output

    except Exception as exc:
        print(f"[RAG VectorStore] query_similar_chunks ERROR: {exc}")
        return []
