"""Text parsing for the historical symptom catalog."""

import re

# Preserve qualifiers such as "(fever, chills)" within one list entry.
SYMPTOM_DELIMITER = re.compile(r"[,;](?![^()]*\))|[\r\n]+")


def split_symptoms(value: str) -> list[str]:
    """Split catalog symptom text while retaining parenthetical qualifiers."""
    return [term for item in SYMPTOM_DELIMITER.split(value) if (term := item.strip())]
