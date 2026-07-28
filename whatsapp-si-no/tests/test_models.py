"""Sección 6.1/6.2 y 9.4: precedencia de estados y clasificación de resultados de negocio."""
from common.models import (
    ESTADO_ACCEPTED,
    ESTADO_DELIVERED,
    ESTADO_FAILED,
    ESTADO_READ,
    ESTADO_SENT,
    RESULTADO_ENTREGADO_SIN_LECTURA,
    RESULTADO_ENVIO_SIN_CONFIRMACION,
    RESULTADO_LEIDO_SIN_RESPUESTA,
    RESULTADO_NO_ENTREGADO,
    RESULTADO_PENDIENTE,
    RESULTADO_RESPONDIO_NO,
    RESULTADO_RESPONDIO_SI,
    clasificar_resultado,
    estado_supera,
)


def test_t10_delivered_no_reemplaza_read():
    assert estado_supera(ESTADO_DELIVERED, ESTADO_READ) is False


def test_avance_normal_de_estados():
    assert estado_supera(ESTADO_SENT, None) is True
    assert estado_supera(ESTADO_DELIVERED, ESTADO_SENT) is True
    assert estado_supera(ESTADO_READ, ESTADO_DELIVERED) is True


def test_failed_es_terminal_no_se_revierte():
    assert estado_supera(ESTADO_DELIVERED, ESTADO_FAILED) is False


def test_evento_repetido_mismo_estado_no_se_considera_avance_pero_no_falla():
    # READ -> READ: no es un "avance" estricto, pero tampoco debe fallar el sistema.
    assert estado_supera(ESTADO_READ, ESTADO_READ) is True


def test_t01_t02_respuesta_valida_clasifica_si_no():
    assert clasificar_resultado(ESTADO_DELIVERED, "SI", None) == RESULTADO_RESPONDIO_SI
    assert clasificar_resultado(ESTADO_DELIVERED, "NO", None) == RESULTADO_RESPONDIO_NO


def test_t06_leido_sin_respuesta():
    assert clasificar_resultado(ESTADO_READ, None, None) == RESULTADO_LEIDO_SIN_RESPUESTA


def test_t07_entregado_sin_lectura_confirmada():
    assert clasificar_resultado(ESTADO_DELIVERED, None, None) == RESULTADO_ENTREGADO_SIN_LECTURA


def test_t08_no_entregado():
    assert clasificar_resultado(ESTADO_FAILED, None, "131026") == RESULTADO_NO_ENTREGADO


def test_envio_sin_confirmacion_para_accepted_o_sent():
    assert clasificar_resultado(ESTADO_ACCEPTED, None, None) == RESULTADO_ENVIO_SIN_CONFIRMACION
    assert clasificar_resultado(ESTADO_SENT, None, None) == RESULTADO_ENVIO_SIN_CONFIRMACION


def test_sin_estado_permanece_pendiente():
    assert clasificar_resultado(None, None, None) == RESULTADO_PENDIENTE


def test_respuesta_valida_tiene_prioridad_sobre_estado_tecnico():
    # Aunque el estado técnico sea FAILED, si existe una respuesta válida asociada
    # (llegó antes del error, p. ej. un reenvío posterior) la respuesta manda.
    assert clasificar_resultado(ESTADO_FAILED, "SI", "131026") == RESULTADO_RESPONDIO_SI
