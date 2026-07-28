"""Integra Fase 7 (paso 47) / sección 3.3 y 6.2: cierre y clasificación de campañas vencidas."""
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from moto import mock_aws

from conftest import load_function_module


@pytest.fixture
def aws_env(monkeypatch):
    with mock_aws():
        region = "us-east-1"
        monkeypatch.setenv("AWS_DEFAULT_REGION", region)
        monkeypatch.setenv("CAMPAIGNS_TABLE", "campaigns-table-test")
        monkeypatch.setenv("OUTBOUND_MESSAGES_TABLE", "outbound-table-test")
        # Sin GENERATE_REPORT_FUNCTION_NAME: el cierre no debe invocar el reporte en esta prueba.

        dynamodb = boto3.client("dynamodb", region_name=region)
        dynamodb.create_table(
            TableName="campaigns-table-test",
            AttributeDefinitions=[{"AttributeName": "campaign_id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "campaign_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        dynamodb.create_table(
            TableName="outbound-table-test",
            AttributeDefinitions=[
                {"AttributeName": "message_id", "AttributeType": "S"},
                {"AttributeName": "campaign_id", "AttributeType": "S"},
                {"AttributeName": "creado_en", "AttributeType": "S"},
            ],
            KeySchema=[{"AttributeName": "message_id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "campaign-index",
                    "KeySchema": [
                        {"AttributeName": "campaign_id", "KeyType": "HASH"},
                        {"AttributeName": "creado_en", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
        )
        yield


def test_cierre_clasifica_pendientes_segun_evidencia(aws_env):
    close_campaign = load_function_module("close_campaign")

    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    campaigns = dynamodb.Table("campaigns-table-test")
    outbound = dynamodb.Table("outbound-table-test")

    fecha_vencida = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    campaigns.put_item(Item={"campaign_id": "camp-1", "estado": "OPEN", "fecha_limite": fecha_vencida})

    ahora = datetime.now(timezone.utc).isoformat()
    outbound.put_item(Item={
        "message_id": "m-si", "campaign_id": "camp-1", "creado_en": ahora,
        "estado_tecnico": "DELIVERED", "respuesta": "SI", "resultado_negocio": "PENDIENTE",
    })
    outbound.put_item(Item={
        "message_id": "m-read", "campaign_id": "camp-1", "creado_en": ahora,
        "estado_tecnico": "READ", "resultado_negocio": "PENDIENTE",
    })
    outbound.put_item(Item={
        "message_id": "m-delivered", "campaign_id": "camp-1", "creado_en": ahora,
        "estado_tecnico": "DELIVERED", "resultado_negocio": "PENDIENTE",
    })
    outbound.put_item(Item={
        "message_id": "m-failed", "campaign_id": "camp-1", "creado_en": ahora,
        "estado_tecnico": "FAILED", "codigo_error": "131026", "resultado_negocio": "PENDIENTE",
    })
    outbound.put_item(Item={
        "message_id": "m-sent", "campaign_id": "camp-1", "creado_en": ahora,
        "estado_tecnico": "SENT", "resultado_negocio": "PENDIENTE",
    })

    resultado = close_campaign.handler({}, None)

    assert resultado["campanas_cerradas"] == 1
    resumen = resultado["detalle"][0]["resumen"]
    assert resumen["RESPONDIO_SI"] == 1
    assert resumen["LEIDO_SIN_RESPUESTA"] == 1
    assert resumen["ENTREGADO_SIN_LECTURA_CONFIRMADA"] == 1
    assert resumen["NO_ENTREGADO"] == 1
    assert resumen["ENVIO_SIN_CONFIRMACION"] == 1

    campana = campaigns.get_item(Key={"campaign_id": "camp-1"})["Item"]
    assert campana["estado"] == "CLOSED"

    mensaje_si = outbound.get_item(Key={"message_id": "m-si"})["Item"]
    assert mensaje_si["resultado_negocio"] == "RESPONDIO_SI"


def test_no_cierra_campanas_aun_vigentes(aws_env):
    close_campaign = load_function_module("close_campaign")

    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    campaigns = dynamodb.Table("campaigns-table-test")
    fecha_futura = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    campaigns.put_item(Item={"campaign_id": "camp-2", "estado": "OPEN", "fecha_limite": fecha_futura})

    resultado = close_campaign.handler({}, None)

    assert resultado["campanas_cerradas"] == 0
    campana = campaigns.get_item(Key={"campaign_id": "camp-2"})["Item"]
    assert campana["estado"] == "OPEN"
