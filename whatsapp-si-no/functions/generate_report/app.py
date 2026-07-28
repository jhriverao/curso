"""Sección 8.5 y 9.2 del manual: CSV operativo y Excel gerencial para actualizar la base corporativa."""
import csv
import io
import os
from collections import Counter

import boto3
from boto3.dynamodb.conditions import Key
from common.dynamo import campaigns_table, outbound_messages_table
from openpyxl import Workbook

s3 = boto3.client("s3")

CSV_COLUMNS = [
    "ID_CLIENTE",
    "CAMPAIGN_ID",
    "META_MESSAGE_ID",
    "ESTADO_ENTREGA",
    "RESULTADO_NEGOCIO",
    "RESPUESTA",
    "FECHA_ENVIO",
    "FECHA_ENTREGA",
    "FECHA_LECTURA",
    "FECHA_RESPUESTA",
    "CODIGO_ERROR",
    "DESCRIPCION_ERROR",
]


def _fetch_messages(campaign_id: str) -> list[dict]:
    result = outbound_messages_table().query(
        IndexName="campaign-index", KeyConditionExpression=Key("campaign_id").eq(campaign_id)
    )
    return result.get("Items", [])


def _build_csv(messages: list[dict]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for message in messages:
        writer.writerow({
            "ID_CLIENTE": message.get("cliente_id", ""),
            "CAMPAIGN_ID": message.get("campaign_id", ""),
            "META_MESSAGE_ID": message.get("wamid", ""),
            "ESTADO_ENTREGA": message.get("estado_tecnico", ""),
            "RESULTADO_NEGOCIO": message.get("resultado_negocio", ""),
            "RESPUESTA": message.get("respuesta", ""),
            "FECHA_ENVIO": message.get("fecha_envio", ""),
            "FECHA_ENTREGA": message.get("fecha_entrega", ""),
            "FECHA_LECTURA": message.get("fecha_lectura", ""),
            "FECHA_RESPUESTA": message.get("fecha_respuesta", ""),
            "CODIGO_ERROR": message.get("codigo_error", ""),
            "DESCRIPCION_ERROR": message.get("descripcion_error", ""),
        })
    return buffer.getvalue().encode("utf-8-sig")


def _build_excel(campaign: dict, messages: list[dict]) -> bytes:
    conteo = Counter(message.get("resultado_negocio", "PENDIENTE") for message in messages)

    workbook = Workbook()
    resumen_sheet = workbook.active
    resumen_sheet.title = "Resumen gerencial"
    resumen_sheet.append(["Campaña", campaign.get("nombre", "")])
    resumen_sheet.append(["Pregunta", campaign.get("pregunta", "")])
    resumen_sheet.append(["Fecha límite", campaign.get("fecha_limite", "")])
    resumen_sheet.append(["Total mensajes", len(messages)])
    resumen_sheet.append([])
    resumen_sheet.append(["Resultado", "Cantidad"])
    for resultado, cantidad in sorted(conteo.items()):
        resumen_sheet.append([resultado, cantidad])

    detalle_sheet = workbook.create_sheet("Detalle")
    detalle_sheet.append(CSV_COLUMNS)
    for message in messages:
        detalle_sheet.append([
            message.get("cliente_id", ""),
            message.get("campaign_id", ""),
            message.get("wamid", ""),
            message.get("estado_tecnico", ""),
            message.get("resultado_negocio", ""),
            message.get("respuesta", ""),
            message.get("fecha_envio", ""),
            message.get("fecha_entrega", ""),
            message.get("fecha_lectura", ""),
            message.get("fecha_respuesta", ""),
            message.get("codigo_error", ""),
            message.get("descripcion_error", ""),
        ])

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def handler(event, context):
    campaign_id = event["campaign_id"]
    campaign = campaigns_table().get_item(Key={"campaign_id": campaign_id}).get("Item") or {}
    messages = _fetch_messages(campaign_id)

    reports_bucket = os.environ["REPORTS_BUCKET"]
    csv_key = f"final-reports/{campaign_id}/reporte_operativo.csv"
    xlsx_key = f"final-reports/{campaign_id}/reporte_gerencial.xlsx"

    s3.put_object(Bucket=reports_bucket, Key=csv_key, Body=_build_csv(messages), ContentType="text/csv")
    s3.put_object(
        Bucket=reports_bucket,
        Key=xlsx_key,
        Body=_build_excel(campaign, messages),
        ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    return {"campaign_id": campaign_id, "csv_key": csv_key, "xlsx_key": xlsx_key, "total_mensajes": len(messages)}
