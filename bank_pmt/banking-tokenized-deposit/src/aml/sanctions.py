"""Sanctions name-screening logic with exact, normalized, and fuzzy matching."""

import logging
from typing import Tuple
from difflib import SequenceMatcher

log = logging.getLogger(__name__)


def normalize_name(name: str) -> str:
    """Normalize a name for matching: lowercase, strip punctuation, collapse whitespace."""
    import re
    name = name.lower()
    name = re.sub(r"[^\w\s]", "", name)  # Remove punctuation
    name = re.sub(r"\s+", " ", name).strip()  # Collapse whitespace
    return name


def exact_match(name: str, sanctions_list: list) -> bool:
    """Check for exact match (after normalization)."""
    norm_name = normalize_name(name)
    for sanction in sanctions_list:
        if normalize_name(sanction.get("entity_name", "")) == norm_name:
            return True
    return False


def fuzzy_match(name: str, sanctions_list: list, threshold: float = 0.85) -> float:
    """Fuzzy name matching using sequence matching. Returns max match score (0-100)."""
    norm_name = normalize_name(name)
    max_score = 0.0

    for sanction in sanctions_list:
        norm_sanction = normalize_name(sanction.get("entity_name", ""))
        # Use SequenceMatcher to compute similarity
        matcher = SequenceMatcher(None, norm_name, norm_sanction)
        ratio = matcher.ratio()  # 0-1 scale
        if ratio > max_score:
            max_score = ratio

    # Convert to 0-100 scale
    return int(max_score * 100)


def screen_name(name: str, country: str, sanctions_list: list) -> Tuple[int, str]:
    """Screen a name/country combination. Return (score, details).

    Score: 0 = no match, 1-50 = fuzzy match, 100 = exact match or country in HRJ.
    """
    HRJ = {"Northland", "Zephyria", "Kragistan", "Port Vexport"}

    # Country check (HRJ)
    if country in HRJ:
        return 100, f"High-risk jurisdiction: {country}"

    # Exact match
    if exact_match(name, sanctions_list):
        return 100, f"Exact name match: {name}"

    # Fuzzy match
    fuzzy_score = fuzzy_match(name, sanctions_list, threshold=0.85)
    if fuzzy_score >= 85:
        return fuzzy_score, f"Fuzzy name match (score {fuzzy_score}): {name}"

    return 0, "No sanctions match"
