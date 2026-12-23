"""Semantic-style code search with local hashed embeddings.

No model download and no third-party package: each chunk becomes a fixed-size
vector of word and character-trigram hashes. Cosine similarity then finds
passages that share meaning-bearing tokens even when the exact keyword is
missing (for example "login" and "sign in" share context words). This is a
lexical vector method, not a neural embedding model.
"""
from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

from ..config import MAX_FILE_BYTES
from .index import iter_files

DIM = 192
TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")
CHUNK_LINES = 35


def _hash(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    number = int.from_bytes(digest, "big")
    return number % DIM, 1.0 if (number >> 8) & 1 else -1.0


def embed(text: str) -> list[float]:
    vector = [0.0] * DIM
    for match in TOKEN.finditer(text):
        word = match.group(0).lower()
        index, sign = _hash("w:" + word)
        vector[index] += sign * 1.0
        for pos in range(len(word) - 2):
            index, sign = _hash("t:" + word[pos:pos + 3])
            vector[index] += sign * 0.3
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def chunks_for(root: str | Path, limit_files: int = 300) -> list[dict]:
    base = Path(root).resolve()
    chunks: list[dict] = []
    for path in iter_files(base, limit=limit_files):
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            text = path.read_text("utf-8", errors="ignore")
        except OSError:
            continue
        lines = text.splitlines()
        rel = path.relative_to(base).as_posix()
        if not lines:
            continue
        for start in range(0, len(lines), CHUNK_LINES):
            part = lines[start:start + CHUNK_LINES]
            if not any(line.strip() for line in part):
                continue
            body = "\n".join(part)[:4000]
            chunks.append({"path": rel, "line": start + 1, "text": body})
    return chunks


def semantic_search(root: str | Path, query: str, limit: int = 10) -> list[dict]:
    query = query.strip()
    if not query:
        return []
    qvec = embed(query)
    terms = {word.lower() for word in TOKEN.findall(query)}
    scored: list[tuple[float, dict]] = []
    for chunk in chunks_for(root):
        score = cosine(qvec, embed(chunk["text"]))
        if score <= 0:
            continue
        # Small bonus for an exact word hit so exact names still rank first.
        bonus = 0.05 * sum(1 for term in terms if term in chunk["text"].lower())
        scored.append((score + bonus, chunk))
    scored.sort(key=lambda item: -item[0])
    results: list[dict] = []
    for score, chunk in scored[:limit]:
        first_line = next((line.strip() for line in chunk["text"].splitlines() if line.strip()), "")
        results.append({
            "path": chunk["path"], "line": chunk["line"], "score": round(min(1.0, score), 4),
            "preview": first_line[:200],
        })
    return results
