"""Fuzzy name matching for OCR text (rapidfuzz when present, difflib otherwise)."""
from __future__ import annotations

try:
    from rapidfuzz import fuzz, process

    def best_match(text: str, choices: list[str], cutoff: int = 75) -> str | None:
        if not text or not choices:
            return None
        r = process.extractOne(text, choices, scorer=fuzz.WRatio, score_cutoff=cutoff)
        return r[0] if r else None

    def ratio(a: str, b: str) -> float:
        return fuzz.ratio(a, b)

except ImportError:  # pragma: no cover
    import difflib

    def best_match(text: str, choices: list[str], cutoff: int = 75) -> str | None:
        if not text or not choices:
            return None
        lower = {c.lower(): c for c in choices}
        m = difflib.get_close_matches(text.lower(), list(lower), n=1, cutoff=cutoff / 100)
        return lower[m[0]] if m else None

    def ratio(a: str, b: str) -> float:
        return difflib.SequenceMatcher(None, a, b).ratio() * 100
