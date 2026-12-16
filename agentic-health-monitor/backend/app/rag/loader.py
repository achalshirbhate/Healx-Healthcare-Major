"""
app/rag/loader.py
Loads and chunks medical reference documents from the medical_docs/ folder.

The folder is resolved relative to the project root (one level above backend/),
so it works both when running from backend/ and from the repo root.
"""
import re
from pathlib import Path
from typing import Dict, List

# Try two possible locations so the loader works regardless of CWD.
# Primary: <repo>/agentic-health-monitor/medical_docs/
# Fallback: <backend>/medical_docs/  (legacy path, kept for safety)
_HERE = Path(__file__).resolve()
_BACKEND_ROOT  = _HERE.parents[2]                           # …/backend/
_PROJECT_ROOT  = _BACKEND_ROOT.parent                       # …/agentic-health-monitor/
_PRIMARY_PATH  = _PROJECT_ROOT / "medical_docs"
_FALLBACK_PATH = _BACKEND_ROOT / "medical_docs"

MEDICAL_DOCS_PATH: Path = _PRIMARY_PATH if _PRIMARY_PATH.exists() else _FALLBACK_PATH


def chunk_text(text: str, chunk_size: int = 600, overlap: int = 100) -> List[str]:
    """
    Split text into overlapping chunks of approximately `chunk_size` characters.
    Overlap ensures that context spanning a chunk boundary is not lost.
    """
    text = re.sub(r"\s+", " ", text.strip())
    if not text:
        return []

    words = text.split(" ")
    chunks: List[str] = []
    current: List[str] = []

    for word in words:
        current.append(word)
        if len(" ".join(current)) >= chunk_size:
            chunks.append(" ".join(current).strip())
            # keep the last `overlap` characters worth of words as overlap
            overlap_words: List[str] = []
            overlap_len = 0
            for w in reversed(current):
                overlap_len += len(w) + 1
                overlap_words.insert(0, w)
                if overlap_len >= overlap:
                    break
            current = overlap_words

    if current:
        remainder = " ".join(current).strip()
        if remainder:
            chunks.append(remainder)

    return chunks


def load_documents() -> List[Dict[str, str]]:
    """
    Load all .txt files from MEDICAL_DOCS_PATH and return a list of chunks.
    Each chunk dict has: id, source (filename), text.
    Returns empty list (not an exception) if the folder is missing.
    """
    documents: List[Dict[str, str]] = []

    if not MEDICAL_DOCS_PATH.exists():
        print(f"[RAG Loader] WARNING: medical_docs folder not found at {MEDICAL_DOCS_PATH}")
        return documents

    txt_files = sorted(MEDICAL_DOCS_PATH.glob("*.txt"))
    if not txt_files:
        print(f"[RAG Loader] WARNING: no .txt files found in {MEDICAL_DOCS_PATH}")
        return documents

    for path in txt_files:
        if not path.is_file():
            continue
        raw_text = path.read_text(encoding="utf-8").strip()
        if not raw_text:
            continue
        chunks = chunk_text(raw_text)
        for idx, chunk in enumerate(chunks):
            documents.append({
                "id":     f"{path.stem}_{idx}",
                "source": path.name,
                "text":   chunk,
            })
        print(f"[RAG Loader] Loaded {len(chunks)} chunks from {path.name}")

    print(f"[RAG Loader] Total: {len(documents)} chunks from {len(txt_files)} files")
    return documents
