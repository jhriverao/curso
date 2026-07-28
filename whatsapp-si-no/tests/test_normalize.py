"""Casos T01-T05 y Anexo C del manual."""
from common.normalize import normalize_button_answer, normalize_text_answer


def test_anexo_c_tabla_normalizacion():
    assert normalize_text_answer("Sí") == "SI"
    assert normalize_text_answer("SI") == "SI"
    assert normalize_text_answer("si.") == "SI"
    assert normalize_text_answer("No") == "NO"
    assert normalize_text_answer("NO!") == "NO"
    assert normalize_text_answer("Claro") == "INVALIDA"
    assert normalize_text_answer("Tal vez") == "INVALIDA"


def test_t03_cliente_escribe_si_con_acento():
    assert normalize_text_answer("Sí") == "SI"


def test_t04_cliente_escribe_no_con_puntuacion():
    assert normalize_text_answer("NO.") == "NO"


def test_t05_respuesta_invalida():
    assert normalize_text_answer("Quizás la próxima semana") == "INVALIDA"


def test_texto_vacio_o_none_es_invalida():
    assert normalize_text_answer("") == "INVALIDA"
    assert normalize_text_answer(None) == "INVALIDA"


def test_t01_boton_si():
    assert normalize_button_answer("SI|abc-123") == "SI"


def test_t02_boton_no():
    assert normalize_button_answer("NO|abc-123") == "NO"


def test_boton_payload_vacio_es_invalida():
    assert normalize_button_answer("") == "INVALIDA"
    assert normalize_button_answer(None) == "INVALIDA"
