"""Fase 2, pasos 8-9 del manual: normalización y depuración de teléfonos."""
from common.phone import looks_like_mx_fixed_line, normalize_phone


def test_normaliza_quitando_espacios_y_guiones():
    assert normalize_phone("521 551-234-5678") == "5215512345678"


def test_rechaza_vacio_o_none():
    assert normalize_phone("") is None
    assert normalize_phone("   ") is None
    assert normalize_phone(None) is None


def test_rechaza_demasiado_corto_o_largo():
    assert normalize_phone("123") is None
    assert normalize_phone("1" * 20) is None


def test_rechaza_inicio_con_cero():
    assert normalize_phone("0155512345678") is None


def test_detecta_probable_fijo_mexicano():
    assert looks_like_mx_fixed_line("5215512345678") is False  # móvil (13 dígitos, con '1')
    assert looks_like_mx_fixed_line("525551234567") is True  # fijo (12 dígitos, sin '1')


def test_no_marca_fijo_numeros_de_otros_paises():
    assert looks_like_mx_fixed_line("12025550123") is False
