from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Blocklist:
    words: tuple[str, ...]
    phrases: tuple[str, ...]

    @property
    def total(self) -> int:
        return len(self.words) + len(self.phrases)


def _dedupe_sorted(items: list[str]) -> tuple[str, ...]:
    return tuple(sorted(set(items)))


def _load_terms_from_file(path: Path, words: list[str], phrases: list[str]) -> None:
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip().lower()
        if not line or line.startswith("#"):
            continue
        if " " in line:
            phrases.append(line)
        else:
            words.append(line)


def load_blocklist(
    config_dir: Path,
    wordlist_file: str | None,
    custom_blacklist_file: str | None,
    extra_words: list[str],
) -> Blocklist:
    words: list[str] = []
    phrases: list[str] = []

    if wordlist_file:
        path = (config_dir / wordlist_file).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Word list not found: {path}")
        _load_terms_from_file(path, words, phrases)

    if custom_blacklist_file:
        custom_path = (config_dir / custom_blacklist_file).resolve()
        from swear_detector.blacklist import ensure_blacklist_file

        ensure_blacklist_file(custom_path)
        _load_terms_from_file(custom_path, words, phrases)

    for raw in extra_words:
        line = raw.strip().lower()
        if not line:
            continue
        if " " in line:
            phrases.append(line)
        else:
            words.append(line)

    return Blocklist(words=_dedupe_sorted(words), phrases=_dedupe_sorted(phrases))
