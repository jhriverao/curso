"""Validación criptográfica de la firma del webhook de Meta (X-Hub-Signature-256), sección 10.1 / caso T12."""
import hashlib
import hmac


def is_valid_signature(app_secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    """`signature_header` es el valor completo del encabezado, con prefijo 'sha256='."""
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    received_digest = signature_header[len("sha256=") :]
    expected_digest = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(received_digest, expected_digest)
