"""Fase 2 y sección 8.1-8.2 del manual: carga, validación, deduplicación y alta de clientes.

Se dispara con un evento S3 PUT sobre objetos con la forma:
    incoming/{campaign_id}/{archivo}.csv

Nunca inicia el envío de mensajes (regla de la sección 8.3): solo dictamina
elegibilidad y escribe un reporte de validación en el bucket de reportes.
"""
import csv
import io
import json
import os
from datetime import datetime, timezone

import boto3
from common.phone import looks_like_mx_fixed_line, normalize_phone
from common.dynamo import customers_table

s3 = boto3.client("s3")

REQUIRED_COLUMNS = [
    "ID_CLIENTE",
    "NOMBRE",
    "TELEFONO",
    "CONSENTIMIENTO_WHATSAPP",
    "FECHA_CONSENTIMIENTO",
    "ORIGEN_CONSENTIMIENTO",
    "ACTIVO",
]


def _campaign_id_from_key(key: str) -> str:
    parts = key.split("/")
    if len(parts) < 3 or parts[0] != "incoming":
        raise ValueError(f"Ruta de archivo inesperada, se esperaba incoming/{{campaign_id}}/archivo.csv: {key}")
    return parts[1]


def _validate_row(row: dict, seen_phones: set[str], seen_ids: set[str]) -> tuple[dict | None, str | None]:
    missing = [col for col in REQUIRED_COLUMNS if not row.get(col, "").strip()]
    if missing:
        return None, f"Columnas vacías: {', '.join(missing)}"

    cliente_id = row["ID_CLIENTE"].strip()
    if cliente_id in seen_ids:
        return None, "ID_CLIENTE duplicado en el archivo"

    phone = normalize_phone(row["TELEFONO"])
    if phone is None:
        return None, "Teléfono inválido o vacío"
    if phone in seen_phones:
        return None, "Teléfono duplicado en el archivo"
    if looks_like_mx_fixed_line(phone):
        return None, "Probable número fijo, requiere revisión manual"

    consentimiento = row["CONSENTIMIENTO_WHATSAPP"].strip().upper()
    if consentimiento != "SI":
        return None, "Sin consentimiento vigente"

    activo = row["ACTIVO"].strip().upper()
    if activo != "SI":
        return None, "Registro inactivo"

    seen_ids.add(cliente_id)
    seen_phones.add(phone)

    return {
        "ID_CLIENTE": cliente_id,
        "NOMBRE": row["NOMBRE"].strip(),
        "TELEFONO": phone,
        "FECHA_CONSENTIMIENTO": row["FECHA_CONSENTIMIENTO"].strip(),
        "ORIGEN_CONSENTIMIENTO": row["ORIGEN_CONSENTIMIENTO"].strip(),
    }, None


def _upsert_customer(record: dict) -> None:
    table = customers_table()
    now = datetime.now(timezone.utc).isoformat()
    existing = table.get_item(Key={"ID_CLIENTE": record["ID_CLIENTE"]}).get("Item")
    if existing and existing.get("whatsapp_opt_out_at"):
        # La baja previa (regla 3.5) tiene prioridad: no se reactiva por una nueva carga.
        return
    table.put_item(
        Item={
            "ID_CLIENTE": record["ID_CLIENTE"],
            "nombre": record["NOMBRE"],
            "telefono": record["TELEFONO"],
            "whatsapp_opt_in": True,
            "whatsapp_opt_in_at": record["FECHA_CONSENTIMIENTO"],
            "whatsapp_opt_in_source": record["ORIGEN_CONSENTIMIENTO"],
            "whatsapp_enabled": True,
            "actualizado_en": now,
        }
    )


def handler(event, context):
    reports_bucket = os.environ["REPORTS_BUCKET"]
    resultados = []

    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]
        campaign_id = _campaign_id_from_key(key)

        raw = s3.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(raw))

        elegibles: list[dict] = []
        rechazados: list[dict] = []
        seen_phones: set[str] = set()
        seen_ids: set[str] = set()

        for row in reader:
            valid_record, motivo = _validate_row(row, seen_phones, seen_ids)
            if valid_record:
                elegibles.append(valid_record)
                _upsert_customer(valid_record)
            else:
                rechazados.append({"fila": row, "motivo": motivo})

        reporte = {
            "campaign_id": campaign_id,
            "archivo_origen": key,
            "total_filas": len(elegibles) + len(rechazados),
            "elegibles": len(elegibles),
            "rechazados": len(rechazados),
            "detalle_elegibles": elegibles,
            "detalle_rechazados": rechazados,
            "generado_en": datetime.now(timezone.utc).isoformat(),
        }
        report_key = f"validation-reports/{campaign_id}/reporte_validacion.json"
        s3.put_object(
            Bucket=reports_bucket,
            Key=report_key,
            Body=json.dumps(reporte, ensure_ascii=False, indent=2).encode("utf-8"),
            ContentType="application/json",
        )
        resultados.append({"campaign_id": campaign_id, "reporte_key": report_key, **{
            "elegibles": len(elegibles), "rechazados": len(rechazados),
        }})

    return {"resultados": resultados}
