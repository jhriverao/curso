"""Sección 8.3 del manual: acción independiente 'AUTORIZAR ENVÍO'.

La carga del CSV nunca dispara el envío. Esta función es el único punto que
encola mensajes salientes, y exige confirmación explícita del presupuesto y
un responsable identificado para quedar registrado en auditoría (el control
de rol se aplica en el autorizador de API Gateway / IAM, fuera de este código).
"""
import json
import os
import uuid
from datetime import datetime, timezone

import boto3
from common.costs import estimar_costo_total
from common.dynamo import campaigns_table, outbound_messages_table
from common.models import CAMPANA_AUTHORIZED, CAMPANA_DRAFT, CAMPANA_OPEN, CAMPANA_VALIDATED, ESTADO_QUEUED

s3 = boto3.client("s3")
sqs = boto3.client("sqs")

ESTADOS_AUTORIZABLES = {CAMPANA_DRAFT, CAMPANA_VALIDATED}


def _response(status_code: int, body: dict):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def _load_eligible_customers(reports_bucket: str, campaign_id: str) -> list[dict]:
    key = f"validation-reports/{campaign_id}/reporte_validacion.json"
    body = s3.get_object(Bucket=reports_bucket, Key=key)["Body"].read()
    return json.loads(body)["detalle_elegibles"]


def handler(event, context):
    path_params = event.get("pathParameters") or {}
    campaign_id = path_params.get("campaign_id")
    if not campaign_id:
        return _response(400, {"error": "Falta campaign_id en la ruta"})

    try:
        payload = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "Cuerpo JSON inválido"})

    autorizado_por = payload.get("autorizado_por")
    if not autorizado_por:
        return _response(400, {"error": "Se requiere 'autorizado_por' para registrar la auditoría"})
    if payload.get("confirmar_presupuesto") is not True:
        return _response(400, {"error": "Se requiere 'confirmar_presupuesto': true tras revisar el costo máximo"})

    table = campaigns_table()
    campaign = table.get_item(Key={"campaign_id": campaign_id}).get("Item")
    if not campaign:
        return _response(404, {"error": "Campaña no encontrada"})
    if campaign["estado"] not in ESTADOS_AUTORIZABLES:
        return _response(409, {"error": f"La campaña está en estado {campaign['estado']} y no puede autorizarse"})

    reports_bucket = os.environ["REPORTS_BUCKET"]
    elegibles = _load_eligible_customers(reports_bucket, campaign_id)
    if not elegibles:
        return _response(409, {"error": "No hay clientes elegibles validados para esta campaña"})

    presupuesto = estimar_costo_total(len(elegibles), campaign.get("categoria", "MARKETING"))

    queue_url = os.environ["SEND_QUEUE_URL"]
    outbound_table = outbound_messages_table()
    now = datetime.now(timezone.utc).isoformat()

    for cliente in elegibles:
        message_id = str(uuid.uuid4())
        outbound_table.put_item(
            Item={
                "message_id": message_id,
                "campaign_id": campaign_id,
                "cliente_id": cliente["ID_CLIENTE"],
                "telefono": cliente["TELEFONO"],
                "estado_tecnico": ESTADO_QUEUED,
                "resultado_negocio": "PENDIENTE",
                "intentos": 0,
                "creado_en": now,
            }
        )
        sqs.send_message(
            QueueUrl=queue_url,
            MessageBody=json.dumps({
                "message_id": message_id,
                "campaign_id": campaign_id,
                "cliente_id": cliente["ID_CLIENTE"],
                "nombre": cliente["NOMBRE"],
                "telefono": cliente["TELEFONO"],
            }),
            MessageGroupId=campaign_id,
            MessageDeduplicationId=message_id,
        )

    table.update_item(
        Key={"campaign_id": campaign_id},
        UpdateExpression=(
            "SET estado = :abierto, autorizado_por = :quien, autorizado_en = :cuando, "
            "costo_estimado = :costo, clientes_encolados = :total"
        ),
        ExpressionAttributeValues={
            ":abierto": CAMPANA_OPEN,
            ":quien": autorizado_por,
            ":cuando": now,
            ":costo": presupuesto,
            ":total": len(elegibles),
        },
    )

    return _response(200, {
        "campaign_id": campaign_id,
        "estado": CAMPANA_OPEN,
        "clientes_encolados": len(elegibles),
        "presupuesto": presupuesto,
    })
