"""Fase 7 (pasos 42-48) del manual: webhook de verificación (GET) y de eventos (POST).

Reglas aplicadas aquí:
- 10.1: validación criptográfica de la firma antes de procesar cualquier evento (caso T12).
- Paso 44: cada evento crudo se guarda antes de procesarse, con idempotencia (caso T09).
- 9.4: un estado menos avanzado no debe sobrescribir uno superior (DELIVERED no reemplaza READ, caso T10).
- 9.3: orden de asociación de respuestas: correlation_token > contexto > último mensaje pendiente > revisión manual.
- 3.2: la primera respuesta válida es la oficial; las posteriores se auditan sin sobrescribir (caso T11).
- 3.5: cualquier solicitud de baja actualiza el opt-out de inmediato (caso T15).
"""
import base64
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key
from common.dynamo import customers_table, inbound_responses_table, outbound_messages_table, webhook_events_table
from common.models import (
    ESTADO_DELIVERED,
    ESTADO_FAILED,
    ESTADO_READ,
    ESTADO_SENT,
    estado_supera,
)
from common.normalize import normalize_button_answer, normalize_text_answer
from common.secrets import whatsapp_credentials
from common.signature import is_valid_signature

STATUS_MAP = {
    "sent": ESTADO_SENT,
    "delivered": ESTADO_DELIVERED,
    "read": ESTADO_READ,
    "failed": ESTADO_FAILED,
}

OPT_OUT_KEYWORDS = {"baja", "stop", "cancelar", "no molestar", "bloquear", "detener"}


def _text_response(status_code: int, body: str):
    return {"statusCode": status_code, "headers": {"Content-Type": "text/plain"}, "body": body}


def _json_response(status_code: int, body: dict):
    return {"statusCode": status_code, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}


def _handle_verification(query_params: dict, verify_token: str):
    mode = query_params.get("hub.mode")
    token = query_params.get("hub.verify_token")
    challenge = query_params.get("hub.challenge", "")
    if mode == "subscribe" and token == verify_token:
        return _text_response(200, challenge)
    return _text_response(403, "Verificación fallida")


def _raw_body(event) -> bytes:
    body = event.get("body", "") or ""
    if event.get("isBase64Encoded"):
        return base64.b64decode(body)
    return body.encode("utf-8")


def _event_hash(raw_body: bytes) -> str:
    return hashlib.sha256(raw_body).hexdigest()


def _record_raw_event_once(event_hash: str, payload: dict) -> bool:
    """Guarda el evento crudo antes de procesarlo. Retorna False si ya se había recibido (dedupe, caso T09)."""
    now = datetime.now(timezone.utc).isoformat()
    table = webhook_events_table()
    try:
        table.put_item(
            Item={
                "event_id": event_hash,
                "recibido_en": now,
                "estado_procesamiento": "PENDIENTE",
                "payload_crudo": json.dumps(payload, ensure_ascii=False),
            },
            ConditionExpression="attribute_not_exists(event_id)",
        )
        return True
    except table.meta.client.exceptions.ConditionalCheckFailedException:
        return False


def _mark_event_processed(event_hash: str) -> None:
    webhook_events_table().update_item(
        Key={"event_id": event_hash},
        UpdateExpression="SET estado_procesamiento = :ok",
        ExpressionAttributeValues={":ok": "PROCESADO"},
    )


def _find_outbound_by_wamid(wamid: str) -> dict | None:
    result = outbound_messages_table().query(
        IndexName="wamid-index", KeyConditionExpression=Key("wamid").eq(wamid), Limit=1
    )
    items = result.get("Items", [])
    return items[0] if items else None


def _find_outbound_by_message_id(message_id: str) -> dict | None:
    return outbound_messages_table().get_item(Key={"message_id": message_id}).get("Item")


def _find_last_pending_by_phone(telefono: str) -> dict | None:
    result = outbound_messages_table().query(
        IndexName="phone-index",
        KeyConditionExpression=Key("telefono").eq(telefono),
        ScanIndexForward=False,
    )
    for item in result.get("Items", []):
        if not item.get("respuesta") and item.get("estado_tecnico") != ESTADO_FAILED:
            return item
    return None


def _apply_status_event(status_event: dict) -> None:
    wamid = status_event.get("id")
    estado_meta = status_event.get("status")
    nuevo_estado = STATUS_MAP.get(estado_meta)
    if not wamid or not nuevo_estado:
        return

    message = _find_outbound_by_wamid(wamid)
    if not message:
        return

    if not estado_supera(nuevo_estado, message.get("estado_tecnico")):
        return

    now = datetime.now(timezone.utc).isoformat()
    updates = ["SET estado_tecnico = :estado"]
    values: dict = {":estado": nuevo_estado}

    if nuevo_estado == ESTADO_DELIVERED:
        updates.append("fecha_entrega = :fecha")
        values[":fecha"] = now
    elif nuevo_estado == ESTADO_READ:
        updates.append("fecha_lectura = :fecha")
        values[":fecha"] = now
    elif nuevo_estado == ESTADO_FAILED:
        errors = status_event.get("errors") or [{}]
        updates.append("codigo_error = :codigo, descripcion_error = :desc")
        values[":codigo"] = str(errors[0].get("code", ""))
        values[":desc"] = errors[0].get("title", "Error no especificado por Meta")

    outbound_messages_table().update_item(
        Key={"message_id": message["message_id"]},
        UpdateExpression=", ".join(updates),
        ExpressionAttributeValues=values,
    )


def _extract_answer_and_reference(message: dict) -> tuple[str, str | None, str | None]:
    """Retorna (respuesta_normalizada, correlation_token, wamid_contexto)."""
    if message.get("type") == "button":
        payload = message["button"].get("payload", "")
        respuesta = normalize_button_answer(payload)
        correlation_token = payload.split("|", 1)[1] if "|" in payload else None
        return respuesta, correlation_token, message.get("context", {}).get("id")

    if message.get("type") == "interactive":
        button_reply = message.get("interactive", {}).get("button_reply", {})
        respuesta = normalize_button_answer(button_reply.get("id", ""))
        correlation_token = button_reply.get("id", "").split("|", 1)[1] if "|" in button_reply.get("id", "") else None
        return respuesta, correlation_token, message.get("context", {}).get("id")

    if message.get("type") == "text":
        texto = message.get("text", {}).get("body", "")
        return normalize_text_answer(texto), None, message.get("context", {}).get("id")

    return "INVALIDA", None, message.get("context", {}).get("id")


def _detect_opt_out(message: dict) -> bool:
    if message.get("type") != "text":
        return False
    texto = message.get("text", {}).get("body", "").strip().lower()
    return any(keyword in texto for keyword in OPT_OUT_KEYWORDS)


def _apply_opt_out(telefono: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    result = customers_table().scan(
        FilterExpression="telefono = :tel", ExpressionAttributeValues={":tel": telefono}
    )
    for customer in result.get("Items", []):
        customers_table().update_item(
            Key={"ID_CLIENTE": customer["ID_CLIENTE"]},
            UpdateExpression="SET whatsapp_opt_out_at = :fecha, whatsapp_enabled = :falso",
            ExpressionAttributeValues={":fecha": now, ":falso": False},
        )


def _process_inbound_message(message: dict) -> None:
    telefono = message.get("from")
    texto_original = json.dumps(message, ensure_ascii=False)
    now = datetime.now(timezone.utc).isoformat()

    if _detect_opt_out(message):
        _apply_opt_out(telefono)

    respuesta, correlation_token, wamid_contexto = _extract_answer_and_reference(message)

    outbound_message = None
    if correlation_token:
        outbound_message = _find_outbound_by_message_id(correlation_token)
    if not outbound_message and wamid_contexto:
        outbound_message = _find_outbound_by_wamid(wamid_contexto)
    if not outbound_message and telefono:
        outbound_message = _find_last_pending_by_phone(telefono)

    response_id = str(uuid.uuid4())
    es_primera = False

    if outbound_message and respuesta in ("SI", "NO"):
        es_primera = not bool(outbound_message.get("respuesta"))
        if es_primera:
            outbound_messages_table().update_item(
                Key={"message_id": outbound_message["message_id"]},
                UpdateExpression="SET respuesta = :r, fecha_respuesta = :f, resultado_negocio = :res",
                ExpressionAttributeValues={
                    ":r": respuesta,
                    ":f": now,
                    ":res": "RESPONDIO_SI" if respuesta == "SI" else "RESPONDIO_NO",
                },
            )

    inbound_responses_table().put_item(
        Item={
            "response_id": response_id,
            "message_id": outbound_message["message_id"] if outbound_message else None,
            "telefono": telefono,
            "texto_original": texto_original,
            "respuesta_normalizada": respuesta,
            "es_primera_respuesta": es_primera,
            "requiere_revision_manual": outbound_message is None,
            "fecha": now,
        }
    )


def handler(event, context):
    http_method = event.get("requestContext", {}).get("http", {}).get("method") or event.get("httpMethod")
    query_params = event.get("queryStringParameters") or {}
    credentials = whatsapp_credentials()

    if http_method == "GET":
        return _handle_verification(query_params, credentials["verify_token"])

    raw_body = _raw_body(event)
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    signature_header = headers.get("x-hub-signature-256")

    if not is_valid_signature(credentials["app_secret"], raw_body, signature_header):
        return _json_response(401, {"error": "Firma inválida"})

    payload = json.loads(raw_body.decode("utf-8"))
    event_hash = _event_hash(raw_body)

    if not _record_raw_event_once(event_hash, payload):
        return _json_response(200, {"status": "duplicado, ya procesado"})

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for status_event in value.get("statuses", []):
                _apply_status_event(status_event)
            for message in value.get("messages", []):
                _process_inbound_message(message)

    _mark_event_processed(event_hash)
    return _json_response(200, {"status": "recibido"})
