"""
app/rag/embedder.py
Text embedding for the RAG system.

Primary:  OpenAI text-embedding-3-small  (requires OPENAI_API_KEY)
Fallback: TF-IDF-style bag-of-words with a FIXED shared vocabulary.

The fixed vocabulary is built once from the full document corpus and
persisted as a module-level cache, so both indexing and query calls
produce vectors of the same dimension.
"""
import re
import hashlib
import pickle
from pathlib import Path
from collections import Counter
from math import sqrt, log
from typing import Dict, List, Optional

from app.core.config import get_settings

# ── Cache path for the shared vocabulary ─────────────────────
_VOCAB_CACHE: Path = (
    Path(__file__).resolve().parents[2] / ".chromadb" / "vocab_cache.pkl"
)
_shared_vocab: Optional[List[str]] = None   # built once per process


# ── Helpers ───────────────────────────────────────────────────
def _tokenize(text: str) -> List[str]:
    """Lowercase, strip punctuation, return tokens."""
    return re.sub(r"[^a-z0-9\s]", " ", text.lower()).split()


def _load_vocab_cache() -> Optional[List[str]]:
    global _shared_vocab
    if _shared_vocab is not None:
        return _shared_vocab
    if _VOCAB_CACHE.exists():
        try:
            with open(_VOCAB_CACHE, "rb") as f:
                _shared_vocab = pickle.load(f)
                print(f"[Embedder] Loaded cached vocab: {len(_shared_vocab)} terms")
                return _shared_vocab
        except Exception:
            pass
    return None


def _save_vocab_cache(vocab: List[str]) -> None:
    global _shared_vocab
    _shared_vocab = vocab
    _VOCAB_CACHE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(_VOCAB_CACHE, "wb") as f:
            pickle.dump(vocab, f)
    except Exception as exc:
        print(f"[Embedder] Warning: could not save vocab cache: {exc}")


def build_shared_vocab(texts: List[str], max_terms: int = 2000) -> List[str]:
    """
    Build a shared vocabulary from the full corpus.
    Uses TF-IDF-inspired term weighting to keep the most informative tokens.
    """
    df: Counter = Counter()
    N = len(texts)
    for text in texts:
        tokens = set(_tokenize(text))
        df.update(tokens)

    # Remove stopwords and very common / very rare terms
    stopwords = {
        "the","a","an","and","or","but","in","on","at","to","for","of","with",
        "is","are","was","were","be","been","being","have","has","had","do",
        "does","did","will","would","could","should","may","might","shall",
        "this","that","these","those","it","its","their","them","they",
        "he","she","we","you","i","not","no","from","by","as","if","then",
        "than","so","up","out","about","after","before","over","under",
        "between","into","through","during","without","within","along",
    }

    scored = {}
    for term, freq in df.items():
        if term in stopwords or len(term) < 3 or len(term) > 25:
            continue
        if freq < 2 or freq > N * 0.9:        # too rare or too common
            continue
        idf = log((N + 1) / (freq + 1))
        scored[term] = idf

    vocab = sorted(scored, key=lambda t: scored[t], reverse=True)[:max_terms]
    vocab.sort()   # alphabetical order for deterministic indexing
    print(f"[Embedder] Built shared vocab: {len(vocab)} terms from {N} texts")
    return vocab


def _bow_vector(text: str, vocab: List[str]) -> List[float]:
    """
    Convert text to a TF-weighted bag-of-words vector aligned to `vocab`.
    Uses L2 normalisation so cosine similarity works correctly.
    """
    tokens = _tokenize(text)
    total = max(len(tokens), 1)
    term_freq = Counter(tokens)
    vec = [term_freq.get(w, 0) / total for w in vocab]

    # L2 normalise
    norm = sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


# ── OpenAI client helper ──────────────────────────────────────
def _get_openai_client():
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    try:
        from openai import OpenAI
        return OpenAI(api_key=settings.openai_api_key)
    except Exception:
        return None


# ── Public API ────────────────────────────────────────────────
def create_embeddings(texts: List[str]) -> List[List[float]]:
    """
    Generate embeddings for a list of texts.

    - If OPENAI_API_KEY is set and the client works → use OpenAI embeddings.
    - Otherwise → use the fixed-vocabulary bag-of-words fallback.

    Both paths always return vectors of the same dimension for the same vocab.
    """
    if not texts:
        return []

    # Try OpenAI first
    client = _get_openai_client()
    if client:
        try:
            model = get_settings().openai_embedding_model
            response = client.embeddings.create(model=model, input=texts)
            vecs = [item.embedding for item in response.data]
            print(f"[Embedder] OpenAI embeddings: {len(vecs)} vectors, dim={len(vecs[0])}")
            return vecs
        except Exception as exc:
            print(f"[Embedder] OpenAI embedding failed ({exc}) — using BoW fallback")

    # Bag-of-words fallback with shared vocabulary
    # 1. Try loading cached vocab
    vocab = _load_vocab_cache()

    # 2. If we have many texts (indexing phase), build a fresh vocab
    if vocab is None or len(texts) > 5:
        vocab = build_shared_vocab(texts)
        _save_vocab_cache(vocab)

    if not vocab:
        # Extreme fallback: 1-dim zero vector — ChromaDB will accept it
        print("[Embedder] WARNING: empty vocab — returning zero vectors")
        return [[0.0]] * len(texts)

    vecs = [_bow_vector(t, vocab) for t in texts]
    print(f"[Embedder] BoW fallback: {len(vecs)} vectors, dim={len(vocab)}")
    return vecs
