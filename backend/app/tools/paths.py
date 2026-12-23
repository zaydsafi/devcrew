"""Path containment: agents can only touch the selected project folder."""
from __future__ import annotations

from pathlib import Path


class OutsideProjectError(ValueError):
    pass


def safe_path(root: Path | str, relative: str) -> Path:
    root_path = Path(root).resolve()
    candidate = (root_path / relative).resolve()
    if candidate != root_path and root_path not in candidate.parents:
        raise OutsideProjectError(f"Path escapes the project folder: {relative}")
    return candidate


def read_text(root: Path | str, relative: str, max_bytes: int = 400_000) -> str:
    path = safe_path(root, relative)
    if not path.is_file():
        raise FileNotFoundError(relative)
    data = path.read_bytes()[: max_bytes + 1]
    if b"\x00" in data[:4096]:
        raise ValueError(f"Binary file: {relative}")
    return data[:max_bytes].decode("utf-8", errors="replace")


def write_text(root: Path | str, relative: str, content: str) -> Path:
    path = safe_path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, "utf-8")
    return path


def tree(root: Path | str, max_entries: int = 400) -> list[dict]:
    from ..config import SKIP_DIRS

    root_path = Path(root).resolve()
    entries: list[dict] = []

    def walk(folder: Path, depth: int) -> None:
        if len(entries) >= max_entries or depth > 4:
            return
        try:
            children = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return
        for child in children:
            if child.name in SKIP_DIRS or len(entries) >= max_entries:
                continue
            rel = child.relative_to(root_path).as_posix()
            entries.append({"path": rel, "name": child.name, "type": "dir" if child.is_dir() else "file"})
            if child.is_dir():
                walk(child, depth + 1)

    walk(root_path, 0)
    return entries
