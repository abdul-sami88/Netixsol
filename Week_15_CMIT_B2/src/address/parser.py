"""LLM-powered + deterministic fallback address parser for Lahore addresses."""

from __future__ import annotations

import json
import re
from typing import Optional
from pydantic import BaseModel, Field

from src.config import GEMINI_API_KEY, GROQ_API_KEY
from src.address.normalizer import normalize_address


class ParsedAddress(BaseModel):
    """Structured components extracted from a messy Lahore delivery address."""

    raw_text: str = ""
    normalized_text: str = ""
    house: Optional[str] = Field(default=None, description="House, flat, or plot number")
    street: Optional[str] = Field(default=None, description="Street, lane, or road name/number")
    block: Optional[str] = Field(default=None, description="Block, sector, or phase")
    area: Optional[str] = Field(default=None, description="Neighborhood / housing society")
    landmark: Optional[str] = Field(default=None, description="Nearby landmark, chowk, or market")
    city: str = "Lahore"
    parser_backend: str = "rule_based"


KNOWN_AREAS = [
    "gulberg iii", "gulberg ii", "gulberg i", "gulberg",
    "dha phase 6", "dha phase 5", "dha phase 4", "dha phase 3", "dha phase 2", "dha phase 1", "dha",
    "johar town", "model town", "bahria town", "garden town",
    "walled city", "ichhra", "township", "shahdara", "cantt", "cavalry ground",
    "wapda town", "valencia", "iqbal town", "allama iqbal town", "shadman", "samanabad",
    "faisal town", "muslim town", "cavalry", "data nagar", "anarkali",
]


def _parse_with_gemini(normalized: str) -> Optional[dict]:
    if not GEMINI_API_KEY:
        return None
    try:
        from google import genai

        client = genai.Client(api_key=GEMINI_API_KEY)
        prompt = (
            "Extract JSON with keys house, street, block, area, landmark, city from this "
            f"normalized Lahore Pakistan address. Return ONLY valid JSON.\nAddress: {normalized}"
        )
        resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
        txt = resp.text.strip().strip("`").replace("json\n", "", 1)
        return json.loads(txt)
    except Exception:
        return None


def _parse_with_groq(normalized: str) -> Optional[dict]:
    if not GROQ_API_KEY:
        return None
    try:
        from groq import Groq

        client = Groq(api_key=GROQ_API_KEY)
        prompt = (
            "Extract JSON with keys house, street, block, area, landmark, city from this "
            f"normalized Lahore Pakistan address. Return ONLY valid JSON.\nAddress: {normalized}"
        )
        resp = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
        )
        txt = resp.choices[0].message.content.strip().strip("`").replace("json\n", "", 1)
        return json.loads(txt)
    except Exception:
        return None


def _parse_rule_based(normalized: str) -> dict:
    house_m = re.search(r"\bhouse\s+([a-z0-9-]+)\b", normalized)
    street_m = re.search(r"\bstreet\s+([a-z0-9-]+)\b", normalized)
    if not street_m:
        street_m = re.search(r"\b([a-z0-9\s]+road)\b", normalized)

    # Block / Phase / Sector
    block_parts = []
    phase_m = re.search(r"\bphase\s+([a-z0-9]+)\b", normalized)
    blk_m = re.search(r"\bblock\s+([a-z0-9-]+)\b", normalized)
    sec_m = re.search(r"\bsector\s+([a-z0-9-]+)\b", normalized)
    if phase_m:
        block_parts.append(f"phase {phase_m.group(1)}")
    if blk_m:
        block_parts.append(f"block {blk_m.group(1)}")
    if sec_m:
        block_parts.append(f"sector {sec_m.group(1)}")
    block = " ".join(block_parts) if block_parts else None

    # Area
    area = None
    for candidate in sorted(KNOWN_AREAS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(candidate)}\b", normalized):
            area = candidate
            break

    # Landmark
    landmark = None
    lm_m = re.search(r"\b(?:near|opposite|adjacent|behind)\s+([^,]+)", normalized)
    if lm_m:
        lm_text = lm_m.group(1).strip()
        # Strip trailing area or city if attached
        if area:
            lm_text = re.sub(rf"\b{re.escape(area)}\b.*$", "", lm_text).strip(" ,")
        lm_text = re.sub(r"\blahore\b.*$", "", lm_text).strip(" ,")
        if lm_text:
            landmark = lm_text

    return {
        "house": house_m.group(1) if house_m else None,
        "street": street_m.group(1).strip() if street_m else None,
        "block": block,
        "area": area,
        "landmark": landmark,
        "city": "Lahore",
    }


def parse_address(raw_text: str, use_llm: bool = True) -> ParsedAddress:
    """Normalize and parse a messy Lahore address into structured fields."""
    normalized = normalize_address(raw_text)
    parsed_dict = None
    backend = "rule_based"

    if use_llm:
        parsed_dict = _parse_with_gemini(normalized)
        if parsed_dict:
            backend = "gemini"
        else:
            parsed_dict = _parse_with_groq(normalized)
            if parsed_dict:
                backend = "groq"

    if not parsed_dict:
        parsed_dict = _parse_rule_based(normalized)
        backend = "rule_based"

    return ParsedAddress(
        raw_text=raw_text,
        normalized_text=normalized,
        house=parsed_dict.get("house"),
        street=parsed_dict.get("street"),
        block=parsed_dict.get("block"),
        area=parsed_dict.get("area"),
        landmark=parsed_dict.get("landmark"),
        city=parsed_dict.get("city") or "Lahore",
        parser_backend=backend,
    )
