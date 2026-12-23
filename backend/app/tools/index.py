"""Keyword code index: picks the files most relevant to a task so agents read less."""
from __future__ import annotations

import re
from pathlib import Path

from ..config import MAX_FILE_BYTES, SKIP_DIRS, TEXT_SUFFIXES

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")


def _is_text(path: Path) -> bool:
    if path.suffix.lower() in TEXT_SUFFIXES or path.name in {"Dockerfile", "Makefile", "README", "LICENSE"}:
        return True
    return False


def iter_files(root: str | Path, limit: int = 2000) -> list[Path]:
    base = Path(root)
    files: list[Path] = []
    for path in base.rglob("*"):
        if len(files) >= limit:
            break
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and _is_text(path):
            files.append(path)
    return files


def search_symbol(root: str | Path, symbol: str, limit: int = 40) -> list[dict]:
    base = Path(root).resolve()
    pattern = re.compile(rf"\b{re.escape(symbol)}\b")
    hits: list[dict] = []
    for path in iter_files(base):
        try:
            text = path.read_text("utf-8", errors="ignore")
        except OSError:
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            if pattern.search(line):
                hits.append({"path": path.relative_to(base).as_posix(), "line": number, "text": line.strip()[:200]})
                if len(hits) >= limit:
                    return hits
    return hits


def rank_files(root: str | Path, query: str, limit: int = 8) -> list[str]:
    """Score text files by shared words with the query, plus a bonus for path name matches."""
    terms = {word.lower() for word in WORD.findall(query)}
    if not terms:
        return []
    base = Path(root).resolve()
    scored: list[tuple[int, str]] = []
    for path in iter_files(base):
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            text = path.read_text("utf-8", errors="ignore").lower()
        except OSError:
            continue
        rel = path.relative_to(base).as_posix()
        score = sum(text.count(term) for term in terms)
        score += sum(6 for term in terms if term in rel.lower())
        if score > 0:
            scored.append((score, rel))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [rel for _, rel in scored[:limit]]


def build_context(root: str | Path, query: str, max_chars: int = 12_000) -> str:
    """Return relevant files as data, inside delimiters, within a character budget."""
    base = Path(root)
    chunks: list[str] = []
    used = 0
    for rel in rank_files(base, query):
        try:
            text = (base / rel).read_text("utf-8", errors="ignore")
        except OSError:
            continue
        remaining = max_chars - used
        if remaining < 200:
            break
        snippet = text[:remaining]
        chunks.append(f"<file path=\"{rel}\">\n{snippet}\n</file>")
        used += len(snippet)
    return "\n".join(chunks)


def summarize_tree(root: str | Path, limit: int = 120) -> str:
    base = Path(root).resolve()
    lines = []
    for path in iter_files(base, limit=limit):
        lines.append(path.relative_to(base).as_posix())
    return "\n".join(lines)
