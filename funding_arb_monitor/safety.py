from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


FORBIDDEN_TERMS = tuple(
    "".join(parts)
    for parts in (
        ("create", "_order"),
        ("place", "_order"),
        ("cancel", "_order"),
        ("private", "Post"),
        ("private", "Get"),
        ("with", "draw"),
    )
)

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache"}


@dataclass(frozen=True)
class SafetyFinding:
    path: Path
    line_no: int
    term: str
    line: str


def iter_source_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix in {".py", ".md", ".toml", ".yml", ".yaml"}:
            files.append(path)
    return files


def scan_for_forbidden_terms(root: str | Path) -> list[SafetyFinding]:
    base = Path(root)
    findings: list[SafetyFinding] = []
    for path in iter_source_files(base):
        if path.name == "safety.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for line_no, line in enumerate(text.splitlines(), start=1):
            lowered = line.lower()
            for term in FORBIDDEN_TERMS:
                if term.lower() in lowered:
                    findings.append(SafetyFinding(path, line_no, term, line.strip()))
    return findings
