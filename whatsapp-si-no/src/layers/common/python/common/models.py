"""Constantes de estados técnicos y resultados de negocio (secciones 1.1 y 6 del manual)."""

# Estados técnicos del mensaje (orden de precedencia ascendente; sección 6.1 / 9.4).
ESTADO_QUEUED = "QUEUED"
ESTADO_ACCEPTED = "ACCEPTED"
ESTADO_SENT = "SENT"
ESTADO_DELIVERED = "DELIVERED"
ESTADO_READ = "READ"
ESTADO_FAILED = "FAILED"

# Un estado FAILED es terminal y no participa del orden de avance normal.
PRECEDENCIA_ESTADOS = {
    ESTADO_QUEUED: 0,
    ESTADO_ACCEPTED: 1,
    ESTADO_SENT: 1,
    ESTADO_DELIVERED: 2,
    ESTADO_READ: 3,
    ESTADO_FAILED: 99,
}

# Resultados de negocio (sección 1.1 / 6.2).
RESULTADO_RESPONDIO_SI = "RESPONDIO_SI"
RESULTADO_RESPONDIO_NO = "RESPONDIO_NO"
RESULTADO_LEIDO_SIN_RESPUESTA = "LEIDO_SIN_RESPUESTA"
RESULTADO_ENTREGADO_SIN_LECTURA = "ENTREGADO_SIN_LECTURA_CONFIRMADA"
RESULTADO_NO_ENTREGADO = "NO_ENTREGADO"
RESULTADO_ENVIO_SIN_CONFIRMACION = "ENVIO_SIN_CONFIRMACION"
RESULTADO_PENDIENTE = "PENDIENTE"

# Estados de campaña.
CAMPANA_DRAFT = "DRAFT"
CAMPANA_VALIDATED = "VALIDATED"
CAMPANA_AUTHORIZED = "AUTHORIZED"
CAMPANA_OPEN = "OPEN"
CAMPANA_CLOSED = "CLOSED"
CAMPANA_CANCELLED = "CANCELLED"


def estado_supera(nuevo: str, actual: str | None) -> bool:
    """Determina si `nuevo` es un avance válido sobre `actual` (regla 9.4: DELIVERED no debe reemplazar READ)."""
    if actual is None:
        return True
    if actual == ESTADO_FAILED:
        return False
    return PRECEDENCIA_ESTADOS.get(nuevo, -1) >= PRECEDENCIA_ESTADOS.get(actual, -1)


def clasificar_resultado(estado_tecnico: str | None, respuesta: str | None, codigo_error: str | None) -> str:
    """Aplica la tabla de la sección 6.2 para clasificar el resultado de negocio al cierre."""
    if respuesta in ("SI", "NO"):
        return RESULTADO_RESPONDIO_SI if respuesta == "SI" else RESULTADO_RESPONDIO_NO
    if estado_tecnico == ESTADO_FAILED:
        return RESULTADO_NO_ENTREGADO
    if estado_tecnico == ESTADO_READ:
        return RESULTADO_LEIDO_SIN_RESPUESTA
    if estado_tecnico == ESTADO_DELIVERED:
        return RESULTADO_ENTREGADO_SIN_LECTURA
    if estado_tecnico in (ESTADO_ACCEPTED, ESTADO_SENT):
        return RESULTADO_ENVIO_SIN_CONFIRMACION
    return RESULTADO_PENDIENTE
