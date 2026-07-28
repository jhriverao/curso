"""Caso T12 del manual: firma X-Hub-Signature-256 inválida debe rechazarse."""
import hashlib
import hmac

from common.signature import is_valid_signature

APP_SECRET = "mi-app-secret"


def _sign(body: bytes) -> str:
    digest = hmac.new(APP_SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def test_firma_valida():
    body = b'{"object":"whatsapp_business_account"}'
    assert is_valid_signature(APP_SECRET, body, _sign(body)) is True


def test_firma_invalida_rechazada():
    body = b'{"object":"whatsapp_business_account"}'
    assert is_valid_signature(APP_SECRET, body, "sha256=deadbeef") is False


def test_firma_ausente_rechazada():
    body = b'{"object":"whatsapp_business_account"}'
    assert is_valid_signature(APP_SECRET, body, None) is False


def test_firma_sin_prefijo_rechazada():
    body = b'{"object":"whatsapp_business_account"}'
    assert is_valid_signature(APP_SECRET, body, "deadbeef") is False


def test_cuerpo_modificado_invalida_la_firma():
    body = b'{"object":"whatsapp_business_account"}'
    signature = _sign(body)
    tampered_body = b'{"object":"algo_diferente"}'
    assert is_valid_signature(APP_SECRET, tampered_body, signature) is False
