"""Fórmula de presupuesto (sección 12.5 del manual). Cifras de referencia al 28/07/2026, sujetas a revisión."""

# Tarifas MXN por mensaje entregado en México (sección 12.1).
TARIFA_MARKETING_MXN = 0.5614
TARIFA_UTILIDAD_MXN = 0.1565
TARIFA_AUTENTICACION_MXN = 0.1565

TARIFAS = {
    "MARKETING": TARIFA_MARKETING_MXN,
    "UTILIDAD": TARIFA_UTILIDAD_MXN,
    "AUTENTICACION": TARIFA_AUTENTICACION_MXN,
}

# Rango AWS estimado para un piloto de 100-500 clientes (sección 12.2).
AWS_COSTO_MIN_PILOTO_MXN = 50.0
AWS_COSTO_MAX_PILOTO_MXN = 200.0


def estimar_costo_meta(clientes_elegibles: int, categoria: str = "MARKETING") -> float:
    """Costo máximo de Meta si todos los mensajes se entregan, según la categoría de la plantilla."""
    tarifa = TARIFAS.get(categoria.upper(), TARIFA_MARKETING_MXN)
    return round(clientes_elegibles * tarifa, 2)


def estimar_costo_total(clientes_elegibles: int, categoria: str = "MARKETING") -> dict:
    costo_meta = estimar_costo_meta(clientes_elegibles, categoria)
    return {
        "clientes_elegibles": clientes_elegibles,
        "categoria": categoria.upper(),
        "costo_meta_maximo_mxn": costo_meta,
        "costo_aws_estimado_min_mxn": AWS_COSTO_MIN_PILOTO_MXN,
        "costo_aws_estimado_max_mxn": AWS_COSTO_MAX_PILOTO_MXN,
        "total_estimado_min_mxn": round(costo_meta + AWS_COSTO_MIN_PILOTO_MXN, 2),
        "total_estimado_max_mxn": round(costo_meta + AWS_COSTO_MAX_PILOTO_MXN, 2),
    }
