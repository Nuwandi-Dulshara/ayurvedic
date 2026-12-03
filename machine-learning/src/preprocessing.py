"""Unfitted preprocessing for the supported research input schema."""

from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer

from .feature_engineering import normalize_symptoms


def make_preprocessor() -> ColumnTransformer:
    """Use whole symptom phrases as TF-IDF features."""
    return ColumnTransformer(
        [("symptoms", TfidfVectorizer(analyzer=normalize_symptoms), "Symptoms")],
        remainder="drop",
    )
