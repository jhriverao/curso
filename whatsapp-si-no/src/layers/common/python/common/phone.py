"""Normalización y validación de teléfonos a formato E.164 (Fase 2, paso 8-9 del manual)."""
import re

_NON_DIGITS = re.compile(r"[^\d]")


def normalize_phone(raw: str) -> str | None:
    """Normaliza a E.164 (solo dígitos, sin '+', sin espacios ni guiones).

    Retorna None si el valor no puede considerarse un número móvil válido.
    """
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    digits = _NON_DIGITS.sub("", value)
    if not digits:
        return None
    # Longitud E.164: entre 8 y 15 dígitos (incluye código de país).
    if len(digits) < 8 or len(digits) > 15:
        return None
    if digits[0] == "0":
        return None
    return digits


def looks_like_mx_fixed_line(digits: str) -> bool:
    """Heurística para excluir números fijos mexicanos (52 + 10 dígitos, sin '1' móvil).

    WhatsApp Business en México espera el prefijo 521 para líneas móviles en el
    formato histórico usado por muchos proveedores. Si el número trae 52 seguido
    directamente de 10 dígitos sin el '1' adicional, se marca como probable fijo
    para revisión manual, conforme a la regla de depuración de la Fase 2.
    """
    if not digits.startswith("52"):
        return False
    resto = digits[2:]
    if len(resto) == 10 and not resto.startswith("1"):
        return True
    return False
