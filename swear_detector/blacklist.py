from __future__ import annotations

import re
from pathlib import Path

TERM_RE = re.compile(r"^[a-z0-9][a-z0-9' -]*[a-z0-9]$|^[a-z0-9]$")


def normalize_term(raw: str) -> str:
    return " ".join(raw.strip().lower().split())


def validate_term(term: str) -> str:
    """Return an error message, or empty string if valid."""
    if not term:
        return "Type a word or phrase first."
    if len(term) > 80:
        return "Keep it under 80 characters."
    if not TERM_RE.match(term):
        return "Use letters, numbers, spaces, apostrophes only."
    return ""


def ensure_blacklist_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(
            "# Your personal blacklist — one word or phrase per line\n",
            encoding="utf-8",
        )


def read_custom_terms(path: Path) -> list[str]:
    ensure_blacklist_file(path)
    terms: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = normalize_term(raw)
        if line and not raw.strip().startswith("#"):
            terms.append(line)
    return sorted(set(terms))


def add_custom_term(path: Path, raw: str) -> tuple[bool, str]:
    term = normalize_term(raw)
    error = validate_term(term)
    if error:
        return False, error

    ensure_blacklist_file(path)
    existing = set(read_custom_terms(path))
    if term in existing:
        return False, f"«{term}» is already on your blacklist."

    with path.open("a", encoding="utf-8") as f:
        f.write(term + "\n")
    return True, term


def remove_custom_term(path: Path, term: str) -> bool:
    term = normalize_term(term)
    ensure_blacklist_file(path)
    kept: list[str] = []
    removed = False
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.strip().startswith("#"):
            kept.append(raw)
            continue
        if normalize_term(raw) == term:
            removed = True
            continue
        kept.append(raw)
    if removed:
        path.write_text("\n".join(kept).rstrip() + "\n", encoding="utf-8")
    return removed
