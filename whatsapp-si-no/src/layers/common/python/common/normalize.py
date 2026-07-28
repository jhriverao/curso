"""Normalización de respuestas de texto SI/NO (Anexo C del manual)."""
import unicodedata

_SI_VALUES = {"si", "s"}
_NO_VALUES = {"no", "n"}


def _strip_accents_and_punctuation(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    without_accents = "".join(c for c in normalized if not unicodedata.combining(c))
    return "".join(c for c in without_accents if c.isalnum() or c.isspace()).strip()


def normalize_text_answer(raw: str) -> str:
    """Normaliza texto libre a SI, NO o INVALIDA.

    Ejemplos (Anexo C): "Sí" -> SI, "SI" -> SI, "si." -> SI,
    "No" -> NO, "NO!" -> NO, "Claro" -> INVALIDA, "Tal vez" -> INVALIDA.
    """
    if raw is None:
        return "INVALIDA"
    cleaned = _strip_accents_and_punctuation(raw).lower()
    if cleaned in _SI_VALUES:
        return "SI"
    if cleaned in _NO_VALUES:
        return "NO"
    return "INVALIDA"


def normalize_button_answer(payload: str) -> str:
    """Normaliza el payload de un botón de respuesta rápida (formato 'SI|token' o 'NO|token')."""
    if not payload:
        return "INVALIDA"
    prefix = payload.split("|", 1)[0].strip().upper()
    if prefix in ("SI", "SÍ"):
        return "SI"
    if prefix == "NO":
        return "NO"
    return "INVALIDA"
