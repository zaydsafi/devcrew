"""Find likely secrets (API keys, tokens, private keys) in text and project files."""
from __future__ import annotations

import re
from pathlib import Path

from ..config import MAX_FILE_BYTES
from .index import iter_files

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("openai_or_openrouter_key", re.compile(r"\bsk-(?:or-|proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("gitlab_token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("generic_secret_assignment", re.compile(r"(?i)\b(?:api[_-]?key|secret|password|passwd|token)\b\s*[:=]\s*['\"]([^'\"\s]{12,})['\"]")),
]

ALLOW_WORDS = ("example", "placeholder", "your_", "your-", "changeme", "dummy", "xxxx", "test_", "fake", "demo", "sample")


def masked(value: str) -> str:
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "…" + value[-4:]


def scan_text(text: str, path: str = "", max_findings: int = 50) -> list[dict]:
    findings: list[dict] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if len(findings) >= max_findings:
            break
        if "devcrew-ignore" in line or "pragma: allowlist secret" in line:
            continue
        stripped = line.strip()
        if stripped.startswith(("#", "//", "*", "<!--")):
            continue
        for kind, pattern in PATTERNS:
            match = pattern.search(line)
            if not match:
                continue
            value = match.group(1) if pattern.groups and match.group(1) else match.group(0)
            lowered = value.lower()
            if kind == "generic_secret_assignment" and any(word in lowered for word in ALLOW_WORDS):
                continue
            if kind != "generic_secret_assignment" and any(word in lowered for word in ALLOW_WORDS):
                continue
            findings.append({"path": path, "line": number, "kind": kind, "sample": masked(value)})
            break
    return findings


def scan_files(root: str | Path, files: list[str] | None = None, max_files: int = 400) -> list[dict]:
    base = Path(root).resolve()
    targets: list[Path] = []
    if files is not None:
        for rel in files[:max_files]:
            try:
                target = (base / rel).resolve()
                if base in target.parents and target.is_file():
                    targets.append(target)
            except OSError:
                continue
    else:
        targets = iter_files(base, limit=max_files)
    findings: list[dict] = []
    for path in targets:
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            data = path.read_bytes()
            if b"\x00" in data[:2048]:
                continue
            text = data.decode("utf-8", errors="ignore")
        except OSError:
            continue
        rel = path.relative_to(base).as_posix()
        findings.extend(scan_text(text, rel))
        if len(findings) >= 100:
            break
    return findings[:100]
