"""Sección 12.1/12.5 del manual: fórmula de presupuesto."""
from common.costs import estimar_costo_meta, estimar_costo_total


def test_tarifas_de_referencia_seccion_12_1():
    assert estimar_costo_meta(100, "MARKETING") == 56.14
    assert estimar_costo_meta(500, "MARKETING") == 280.70
    assert estimar_costo_meta(1000, "MARKETING") == 561.40


def test_categoria_utilidad():
    assert estimar_costo_meta(100, "UTILIDAD") == 15.65


def test_categoria_desconocida_usa_marketing_conservador():
    assert estimar_costo_meta(100, "OTRA") == estimar_costo_meta(100, "MARKETING")


def test_estimar_costo_total_incluye_rango_aws():
    resultado = estimar_costo_total(500, "MARKETING")
    assert resultado["costo_meta_maximo_mxn"] == 280.70
    assert resultado["total_estimado_min_mxn"] == 280.70 + 50.0
    assert resultado["total_estimado_max_mxn"] == 280.70 + 200.0
