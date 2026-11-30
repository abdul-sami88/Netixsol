"""Text normalization for messy Lahore / Pakistani courier addresses."""

from __future__ import annotations

import re

ABBREVIATION_MAP = {
    r"\bh\s*[#:\.]?\s*(\d+[a-z]?)\b": r"house \1",
    r"\bmakan\s*(?:no\.?|#)?\s*(\d+[a-z]?)\b": r"house \1",
    r"\bplot\s*(?:no\.?|#)?\s*(\d+[a-z]?)\b": r"house \1",
    r"\bst\s*[#:\.]?\s*(\d+[a-z]?)\b": r"street \1",
    r"\bgali\s*(?:no\.?|#)?\s*(\d+[a-z]?)\b": r"street \1",
    r"\bstr\s*[#:\.]?\s*(\d+[a-z]?)\b": r"street \1",
    r"\bblk\b": "block",
    r"\bph\b": "phase",
    r"\bsec\b": "sector",
    r"\bnr\b": "near",
    r"\bqareeb\b": "near",
    r"\bnazd\b": "near",
    r"\bopp\b": "opposite",
    r"\bsamne\b": "opposite",
    r"\badj\b": "adjacent",
    r"\brd\b": "road",
    r"\bmkt\b": "market",
    r"\bchwk\b": "chowk",
    r"\blhr\b": "lahore",
    r"\bjt\b": "johar town",
    r"\bmt\b": "model town",
    r"\bbt\b": "bahria town",
    r"\bgt\b": "garden town",
    r"\bgulb\b": "gulberg",
    r"\bdha\b": "dha",
}


def normalize_address(raw_text: str) -> str:
    """Normalize raw Pakistani/Lahore address text into clean canonical lowercase form."""
    if not raw_text:
        return ""
    text = raw_text.lower().strip()
    # Replace common separators with spaces/commas
    text = re.sub(r"[/\\|;_]+", ", ", text)
    text = re.sub(r"[#:]", " ", text)
    text = re.sub(r"\s+", " ", text)

    for pattern, replacement in ABBREVIATION_MAP.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    # Clean repeated commas and whitespace
    text = re.sub(r"\s*,\s*", ", ", text)
    text = re.sub(r"(,\s*){2,}", ", ", text)
    text = re.sub(r"\s+", " ", text).strip(" ,.")
    return text
