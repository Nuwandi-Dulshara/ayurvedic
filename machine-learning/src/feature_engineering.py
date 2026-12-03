"""Stateless normalization for catalog symptom lists."""

import unicodedata

from .data_loader import split_symptoms


def normalize_symptoms(value: str) -> tuple[str, ...]:
    """Normalize separators, case, spacing and repeated symptoms."""
    if not isinstance(value, str):
        raise ValueError("Symptoms must be nonempty text.")
    text = unicodedata.normalize("NFC", value).casefold()
    terms = {" ".join(term.split()) for term in split_symptoms(text)}
    if not terms:
        raise ValueError("Provide at least one symptom.")
    return tuple(sorted(terms))
