"""Fase 7 (paso 47) y sección 3.3/6.2 del manual: cierre automático y clasificación de campañas vencidas.

Se invoca periódicamente por EventBridge (barrido de campañas OPEN vencidas) o
manualmente con {"campaign_id": "..."} para un cierre anticipado autorizado
(sección 8.6, procedimiento de cancelación usa el mismo mecanismo con
estado CANCELLED en lugar de CLOSED).
"""
import json
import os
from datetime import datetime, timezone

import boto3
from boto3.dynamodb.conditions import Key
from common.dynamo import campaigns_table, outbound_messages_table
from common.models import CAMPANA_CLOSED, CAMPANA_OPEN, RESULTADO_PENDIENTE, clasificar_resultado

lambda_client = boto3.client("lambda")


def _campaigns_to_close(specific_campaign_id: str | None) -> list[dict]:
    if specific_campaign_id:
        item = campaigns_table().get_item(Key={"campaign_id": specific_campaign_id}).get("Item")
        return [item] if item and item["estado"] == CAMPANA_OPEN else []

    now_iso = datetime.now(timezone.utc).isoformat()
    result = campaigns_table().scan(
        FilterExpression="estado = :abierta AND fecha_limite <= :ahora",
        ExpressionAttributeValues={":abierta": CAMPANA_OPEN, ":ahora": now_iso},
    )
    return result.get("Items", [])


def _classify_pending_messages(campaign_id: str) -> dict:
    table = outbound_messages_table()
    result = table.query(IndexName="campaign-index", KeyConditionExpression=Key("campaign_id").eq(campaign_id))
    conteo: dict[str, int] = {}

    for message in result.get("Items", []):
        if message.get("resultado_negocio") not in (None, RESULTADO_PENDIENTE):
            conteo[message["resultado_negocio"]] = conteo.get(message["resultado_negocio"], 0) + 1
            continue

        resultado = clasificar_resultado(
            message.get("estado_tecnico"), message.get("respuesta"), message.get("codigo_error")
        )
        if resultado != RESULTADO_PENDIENTE:
            table.update_item(
                Key={"message_id": message["message_id"]},
                UpdateExpression="SET resultado_negocio = :r",
                ExpressionAttributeValues={":r": resultado},
            )
        conteo[resultado] = conteo.get(resultado, 0) + 1

    return conteo


def _close_campaign(campaign: dict) -> dict:
    campaign_id = campaign["campaign_id"]
    resumen = _classify_pending_messages(campaign_id)
    now = datetime.now(timezone.utc).isoformat()

    campaigns_table().update_item(
        Key={"campaign_id": campaign_id},
        UpdateExpression="SET estado = :cerrada, cerrado_en = :fecha, resumen_resultados = :resumen",
        ExpressionAttributeValues={":cerrada": CAMPANA_CLOSED, ":fecha": now, ":resumen": resumen},
    )

    report_function = os.environ.get("GENERATE_REPORT_FUNCTION_NAME")
    if report_function:
        lambda_client.invoke(
            FunctionName=report_function,
            InvocationType="Event",
            Payload=json.dumps({"campaign_id": campaign_id}).encode("utf-8"),
        )

    return {"campaign_id": campaign_id, "resumen": resumen}


def handler(event, context):
    specific_campaign_id = (event or {}).get("campaign_id")
    campaigns = _campaigns_to_close(specific_campaign_id)
    resultados = [_close_campaign(campaign) for campaign in campaigns]
    return {"campanas_cerradas": len(resultados), "detalle": resultados}
