"""Integra Fase 7 (pasos 42-48): verificación, firma, idempotencia (T09), precedencia (T10)
y asociación/primera-respuesta-oficial (T11) del webhook, con AWS simulado (moto).
"""
import hashlib
import hmac
import json
from datetime import datetime, timezone

import boto3
import pytest
from moto import mock_aws

from conftest import load_function_module

APP_SECRET = "app-secret-test"
VERIFY_TOKEN = "verify-token-test"


def _sign(body: bytes) -> str:
    digest = hmac.new(APP_SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


@pytest.fixture
def aws_env(monkeypatch):
    with mock_aws():
        region = "us-east-1"
        monkeypatch.setenv("AWS_DEFAULT_REGION", region)
        monkeypatch.setenv("CUSTOMERS_TABLE", "customers-table-test")
        monkeypatch.setenv("OUTBOUND_MESSAGES_TABLE", "outbound-table-test")
        monkeypatch.setenv("INBOUND_RESPONSES_TABLE", "inbound-table-test")
        monkeypatch.setenv("WEBHOOK_EVENTS_TABLE", "webhook-events-table-test")

        dynamodb = boto3.client("dynamodb", region_name=region)
        dynamodb.create_table(
            TableName="customers-table-test",
            AttributeDefinitions=[{"AttributeName": "ID_CLIENTE", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "ID_CLIENTE", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        dynamodb.create_table(
            TableName="outbound-table-test",
            AttributeDefinitions=[
                {"AttributeName": "message_id", "AttributeType": "S"},
                {"AttributeName": "wamid", "AttributeType": "S"},
                {"AttributeName": "telefono", "AttributeType": "S"},
                {"AttributeName": "creado_en", "AttributeType": "S"},
            ],
            KeySchema=[{"AttributeName": "message_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "wamid-index",
                    "KeySchema": [{"AttributeName": "wamid", "KeyType": "HASH"}],
                    "Projection": {"ProjectionType": "ALL"},
                },
                {
                    "IndexName": "phone-index",
                    "KeySchema": [
                        {"AttributeName": "telefono", "KeyType": "HASH"},
                        {"AttributeName": "creado_en", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                },
            ],
        )
        dynamodb.create_table(
            TableName="inbound-table-test",
            AttributeDefinitions=[{"AttributeName": "response_id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "response_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        dynamodb.create_table(
            TableName="webhook-events-table-test",
            AttributeDefinitions=[{"AttributeName": "event_id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "event_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )

        secrets_client = boto3.client("secretsmanager", region_name=region)
        secret = secrets_client.create_secret(
            Name="whatsapp-credentials-test",
            SecretString=json.dumps({
                "access_token": "token-test",
                "app_secret": APP_SECRET,
                "verify_token": VERIFY_TOKEN,
                "phone_number_id": "phone-id-test",
            }),
        )
        monkeypatch.setenv("WHATSAPP_SECRET_ARN", secret["ARN"])

        yield


def _webhook_module(monkeypatch):
    module = load_function_module("webhook")
    from common import secrets as secrets_module
    secrets_module.clear_cache()
    return module


def test_verificacion_get_responde_challenge(aws_env, monkeypatch):
    webhook = _webhook_module(monkeypatch)
    event = {
        "requestContext": {"http": {"method": "GET"}},
        "queryStringParameters": {
            "hub.mode": "subscribe", "hub.verify_token": VERIFY_TOKEN, "hub.challenge": "12345",
        },
    }
    response = webhook.handler(event, None)
    assert response["statusCode"] == 200
    assert response["body"] == "12345"


def test_verificacion_get_token_incorrecto_rechazada(aws_env, monkeypatch):
    webhook = _webhook_module(monkeypatch)
    event = {
        "requestContext": {"http": {"method": "GET"}},
        "queryStringParameters": {
            "hub.mode": "subscribe", "hub.verify_token": "incorrecto", "hub.challenge": "12345",
        },
    }
    response = webhook.handler(event, None)
    assert response["statusCode"] == 403


def _status_event_payload(wamid: str, status: str) -> bytes:
    payload = {
        "object": "whatsapp_business_account",
        "entry": [{"id": "waba-1", "changes": [{"field": "messages", "value": {
            "statuses": [{"id": wamid, "status": status, "timestamp": "1700000000"}],
        }}]}],
    }
    return json.dumps(payload).encode("utf-8")


def test_t12_firma_invalida_rechazada(aws_env, monkeypatch):
    webhook = _webhook_module(monkeypatch)
    body = _status_event_payload("wamid-1", "delivered")
    event = {
        "requestContext": {"http": {"method": "POST"}},
        "headers": {"X-Hub-Signature-256": "sha256=incorrecta"},
        "body": body.decode("utf-8"),
        "isBase64Encoded": False,
    }
    response = webhook.handler(event, None)
    assert response["statusCode"] == 401


def test_t09_webhook_duplicado_no_se_reprocesa(aws_env, monkeypatch):
    webhook = _webhook_module(monkeypatch)
    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    outbound = dynamodb.Table("outbound-table-test")
    outbound.put_item(Item={
        "message_id": "m-1", "wamid": "wamid-1", "telefono": "5215512345678",
        "estado_tecnico": "SENT", "creado_en": datetime.now(timezone.utc).isoformat(),
    })

    body = _status_event_payload("wamid-1", "delivered")
    event = {
        "requestContext": {"http": {"method": "POST"}},
        "headers": {"X-Hub-Signature-256": _sign(body)},
        "body": body.decode("utf-8"),
        "isBase64Encoded": False,
    }

    first = webhook.handler(event, None)
    second = webhook.handler(event, None)

    assert first["statusCode"] == 200
    assert "duplicado" in json.loads(second["body"])["status"]

    events_table = dynamodb.Table("webhook-events-table-test")
    assert events_table.scan()["Count"] == 1

    mensaje = outbound.get_item(Key={"message_id": "m-1"})["Item"]
    assert mensaje["estado_tecnico"] == "DELIVERED"


def test_t10_delivered_no_sobrescribe_read(aws_env, monkeypatch):
    webhook = _webhook_module(monkeypatch)
    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    outbound = dynamodb.Table("outbound-table-test")
    outbound.put_item(Item={
        "message_id": "m-2", "wamid": "wamid-2", "telefono": "5215512345679",
        "estado_tecnico": "READ", "creado_en": datetime.now(timezone.utc).isoformat(),
    })

    body = _status_event_payload("wamid-2", "delivered")
    event = {
        "requestContext": {"http": {"method": "POST"}},
        "headers": {"X-Hub-Signature-256": _sign(body)},
        "body": body.decode("utf-8"),
        "isBase64Encoded": False,
    }
    webhook.handler(event, None)

    mensaje = outbound.get_item(Key={"message_id": "m-2"})["Item"]
    assert mensaje["estado_tecnico"] == "READ"


def test_t11_primera_respuesta_es_oficial_segunda_se_audita(aws_env, monkeypatch):
    webhook = _webhook_module(monkeypatch)
    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    outbound = dynamodb.Table("outbound-table-test")
    outbound.put_item(Item={
        "message_id": "m-3", "wamid": "wamid-3", "telefono": "5215512399999",
        "estado_tecnico": "DELIVERED", "creado_en": datetime.now(timezone.utc).isoformat(),
    })

    def _message_event_payload(payload_button: str) -> bytes:
        payload = {
            "object": "whatsapp_business_account",
            "entry": [{"id": "waba-1", "changes": [{"field": "messages", "value": {
                "messages": [{
                    "from": "5215512399999", "id": "wamid-inbound-1", "type": "button",
                    "button": {"payload": payload_button, "text": payload_button.split("|")[0]},
                }],
            }}]}],
        }
        return json.dumps(payload).encode("utf-8")

    body_si = _message_event_payload("SI|m-3")
    webhook.handler({
        "requestContext": {"http": {"method": "POST"}},
        "headers": {"X-Hub-Signature-256": _sign(body_si)},
        "body": body_si.decode("utf-8"), "isBase64Encoded": False,
    }, None)

    body_no = _message_event_payload("NO|m-3")
    webhook.handler({
        "requestContext": {"http": {"method": "POST"}},
        "headers": {"X-Hub-Signature-256": _sign(body_no)},
        "body": body_no.decode("utf-8"), "isBase64Encoded": False,
    }, None)

    mensaje = outbound.get_item(Key={"message_id": "m-3"})["Item"]
    assert mensaje["respuesta"] == "SI"
    assert mensaje["resultado_negocio"] == "RESPONDIO_SI"

    inbound_table = dynamodb.Table("inbound-table-test")
    respuestas = inbound_table.scan()["Items"]
    assert len(respuestas) == 2
    primeras = [r for r in respuestas if r["es_primera_respuesta"]]
    assert len(primeras) == 1
    assert primeras[0]["respuesta_normalizada"] == "SI"
