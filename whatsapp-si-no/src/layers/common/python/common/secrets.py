"""Acceso a AWS Secrets Manager (token, App Secret, verify token) con caché en memoria del contenedor Lambda."""
import json
import os

import boto3

_client = boto3.client("secretsmanager")
_cache: dict[str, dict] = {}


def _get_secret_dict(secret_arn_env_var: str) -> dict:
    arn = os.environ[secret_arn_env_var]
    if arn not in _cache:
        response = _client.get_secret_value(SecretId=arn)
        _cache[arn] = json.loads(response["SecretString"])
    return _cache[arn]


def whatsapp_credentials() -> dict:
    """Retorna {access_token, app_secret, verify_token, phone_number_id}."""
    return _get_secret_dict("WHATSAPP_SECRET_ARN")


def clear_cache() -> None:
    """Utilidad para pruebas y para forzar relectura tras una rotación de secretos."""
    _cache.clear()
