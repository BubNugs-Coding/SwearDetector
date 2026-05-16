from __future__ import annotations

import re
from typing import Optional

from swear_detector.wordlist import Blocklist

WORD_RE = re.compile(r"[a-z0-9']+")


def normalize_text(text: str) -> str:
    return text.lower().strip().replace("*", "")


def tokenize(text: str) -> list[str]:
    return WORD_RE.findall(normalize_text(text))


def find_profanity(text: str, blocklist: Blocklist) -> Optional[str]:
    if not text:
        return None

    normalized = normalize_text(text)
    if not normalized:
        return None

    blocked_words = set(blocklist.words)
    for token in tokenize(text):
        if token in blocked_words:
            return token

    for phrase in blocklist.phrases:
        if phrase in normalized:
            return phrase

    for word in blocklist.words:
        if len(word) < 4:
            continue
        pattern = rf"\b{re.escape(word)}\b"
        if re.search(pattern, normalized):
            return word

    return None
