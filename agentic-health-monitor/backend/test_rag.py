"""
test_rag.py — run from backend/ directory
Tests document loading, ChromaDB indexing, and retrieval.
"""
import os, sys
os.environ.setdefault("GROQ_API_KEY",   "placeholder")
os.environ.setdefault("SUPABASE_URL",   "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_KEY",   "placeholder")
os.environ.setdefault("DATABASE_URL",   "sqlite:///./reports.db")

sys.path.insert(0, ".")

from app.rag.loader import load_documents, MEDICAL_DOCS_PATH
from app.rag.vector_store import build_collection, query_similar_chunks

print("=" * 60)
print("RAG TEST")
print("=" * 60)

print(f"\n[1] Medical docs path: {MEDICAL_DOCS_PATH}")
print(f"    Exists: {MEDICAL_DOCS_PATH.exists()}")

docs = load_documents()
print(f"\n[2] Documents loaded: {len(docs)}")
for d in docs[:3]:
    print(f"    {d['id']} | {d['text'][:80]}...")

print("\n[3] Building collection (force_reindex=True)...")
col = build_collection(force_reindex=True)
print(f"    Collection count: {col.count()}")

queries = [
    "chest pain radiating to arm",
    "high blood pressure emergency",
    "fever with neck stiffness",
    "blood sugar low hypoglycemia",
    "shortness of breath SpO2 oxygen",
]

print("\n[4] Retrieval tests:")
all_pass = True
for q in queries:
    chunks = query_similar_chunks(q, top_k=2)
    status = "PASS" if len(chunks) > 0 else "FAIL"
    if status == "FAIL":
        all_pass = False
    src = chunks[0]["source"] if chunks else "none"
    score = chunks[0]["score"] if chunks else 0
    print(f"    [{status}] '{q}' → {len(chunks)} chunks (top: {src}, score={score:.3f})")

print("\n" + ("=" * 60))
print("RAG TEST:", "ALL PASS" if all_pass else "SOME FAILURES")
print("=" * 60)
