"""Sección 8.2 del manual: alta de campaña (nombre, pregunta, plantilla y fecha límite).

Expuesta vía API Gateway (POST /campaigns). Crea el registro en estado DRAFT;
la carga del CSV y la autorización de envío son pasos independientes.
"""
import json
import uuid
from datetime import datetime, timezone

from common.dynamo import campaigns_table
from common.models import CAMPANA_DRAFT

REQUIRED_FIELDS = ["nombre", "pregunta", "plantilla_nombre", "fecha_limite", "responsable"]


def _response(status_code: int, body: dict):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def handler(event, context):
    try:
        payload = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _response(400, {"error": "Cuerpo JSON inválido"})

    missing = [field for field in REQUIRED_FIELDS if not payload.get(field)]
    if missing:
        return _response(400, {"error": f"Campos requeridos faltantes: {', '.join(missing)}"})

    campaign_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    item = {
        "campaign_id": campaign_id,
        "nombre": payload["nombre"],
        "pregunta": payload["pregunta"],
        "plantilla_nombre": payload["plantilla_nombre"],
        "idioma": payload.get("idioma", "es_MX"),
        "categoria": payload.get("categoria", "MARKETING"),
        "fecha_limite": payload["fecha_limite"],
        "responsable": payload["responsable"],
        "estado": CAMPANA_DRAFT,
        "creado_en": now,
    }
    campaigns_table().put_item(Item=item)

    return _response(201, {
        "campaign_id": campaign_id,
        "estado": CAMPANA_DRAFT,
        "siguiente_paso": f"Cargar CSV en incoming/{campaign_id}/ y luego autorizar el envío.",
    })
