"""Fase 7 (pasos 40-41) y sección 10.2 del manual: envío de la plantilla SI/NO.

Consume la cola SQS de envíos. El registro en OutboundMessages ya existe
(creado por authorize_send) antes de llamar a Meta, cumpliendo la regla de
"crear un registro de mensaje antes de llamar a Meta".
"""
import json
import os
from datetime import datetime, timezone

from common.dynamo import campaigns_table, customers_table, outbound_messages_table
from common.models import ESTADO_ACCEPTED, ESTADO_FAILED
from common.secrets import whatsapp_credentials
from common.whatsapp_client import WhatsAppApiError, send_template_message

ORG_NAME = os.environ.get("ORG_NAME", "[Nombre de la organización]")
MAX_INTENTOS = int(os.environ.get("MAX_INTENTOS_ENVIO", "5"))


def _mark_failed(message_id: str, error_code: str, description: str) -> None:
    outbound_messages_table().update_item(
        Key={"message_id": message_id},
        UpdateExpression="SET estado_tecnico = :estado, codigo_error = :codigo, descripcion_error = :desc",
        ExpressionAttributeValues={":estado": ESTADO_FAILED, ":codigo": error_code, ":desc": description},
    )


def _mark_sent(message_id: str, wamid: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    outbound_messages_table().update_item(
        Key={"message_id": message_id},
        UpdateExpression="SET estado_tecnico = :estado, wamid = :wamid, fecha_envio = :fecha",
        ExpressionAttributeValues={":estado": ESTADO_ACCEPTED, ":wamid": wamid, ":fecha": now},
    )


def _increment_attempts(message_id: str) -> int:
    result = outbound_messages_table().update_item(
        Key={"message_id": message_id},
        UpdateExpression="SET intentos = if_not_exists(intentos, :cero) + :uno",
        ExpressionAttributeValues={":cero": 0, ":uno": 1},
        ReturnValues="UPDATED_NEW",
    )
    return int(result["Attributes"]["intentos"])


def _process_record(body: dict) -> None:
    message_id = body["message_id"]
    campaign_id = body["campaign_id"]
    cliente_id = body["cliente_id"]
    telefono = body["telefono"]
    nombre = body["nombre"]

    customer = customers_table().get_item(Key={"ID_CLIENTE": cliente_id}).get("Item")
    if not customer or not customer.get("whatsapp_enabled", True) or customer.get("whatsapp_opt_out_at"):
        _mark_failed(message_id, "OPT_OUT", "Cliente dado de baja o deshabilitado antes del envío")
        return

    campaign = campaigns_table().get_item(Key={"campaign_id": campaign_id}).get("Item")
    if not campaign:
        _mark_failed(message_id, "CAMPANA_NO_ENCONTRADA", f"Campaña {campaign_id} no existe")
        return

    credentials = whatsapp_credentials()
    intentos = _increment_attempts(message_id)

    try:
        wamid = send_template_message(
            access_token=credentials["access_token"],
            phone_number_id=credentials["phone_number_id"],
            to_phone_e164=telefono,
            template_name=campaign["plantilla_nombre"],
            language_code=campaign.get("idioma", "es_MX"),
            body_parameters=[nombre, ORG_NAME, campaign["pregunta"], campaign["fecha_limite"]],
            correlation_token=message_id,
        )
    except WhatsAppApiError as exc:
        if exc.is_retryable and intentos < MAX_INTENTOS:
            # No reintentado automáticamente si ya se agotaron los intentos (tabla 10.2);
            # se propaga la excepción para que SQS reintente con backoff/visibility timeout
            # y finalmente enrute a la cola de mensajes fallidos (DLQ) si persiste.
            raise
        _mark_failed(message_id, exc.error_code or str(exc.status_code), exc.message)
        return

    _mark_sent(message_id, wamid)


def handler(event, context):
    for record in event["Records"]:
        body = json.loads(record["body"])
        _process_record(body)
    return {"procesados": len(event["Records"])}
