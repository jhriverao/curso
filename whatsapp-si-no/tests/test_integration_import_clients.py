"""Integra Fase 2 / sección 8.1-8.2: carga, validación y alta de clientes, con AWS simulado (moto)."""
import json
import os

import boto3
import pytest
from moto import mock_aws

from conftest import load_function_module

CSV_CONTENT = """ID_CLIENTE,NOMBRE,TELEFONO,CONSENTIMIENTO_WHATSAPP,FECHA_CONSENTIMIENTO,ORIGEN_CONSENTIMIENTO,ACTIVO
1000345,Juan Perez,5215512345678,SI,2026-05-15,Contrato digital,SI
1000346,Maria Lopez,,SI,2026-05-15,Contrato digital,SI
1000347,Pedro Ruiz,5215512345678,SI,2026-05-15,Contrato digital,SI
1000348,Ana Torres,5215587654321,NO,2026-05-15,Contrato digital,SI
1000349,Luis Gomez,5215512399999,SI,2026-05-15,Contrato digital,NO
"""


@pytest.fixture
def aws_env(monkeypatch):
    with mock_aws():
        region = "us-east-1"
        monkeypatch.setenv("AWS_DEFAULT_REGION", region)
        monkeypatch.setenv("REPORTS_BUCKET", "reports-bucket-test")
        monkeypatch.setenv("CUSTOMERS_TABLE", "customers-table-test")

        s3 = boto3.client("s3", region_name=region)
        s3.create_bucket(Bucket="intake-bucket-test")
        s3.create_bucket(Bucket="reports-bucket-test")
        s3.put_object(Bucket="intake-bucket-test", Key="incoming/camp-1/clientes.csv", Body=CSV_CONTENT.encode("utf-8"))

        dynamodb = boto3.client("dynamodb", region_name=region)
        dynamodb.create_table(
            TableName="customers-table-test",
            AttributeDefinitions=[{"AttributeName": "ID_CLIENTE", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "ID_CLIENTE", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        yield s3


def test_carga_valida_dedupe_y_reporte(aws_env):
    import_clients = load_function_module("import_clients")

    event = {
        "Records": [
            {"s3": {"bucket": {"name": "intake-bucket-test"}, "object": {"key": "incoming/camp-1/clientes.csv"}}}
        ]
    }
    resultado = import_clients.handler(event, None)

    resumen = resultado["resultados"][0]
    assert resumen["campaign_id"] == "camp-1"
    assert resumen["elegibles"] == 1
    assert resumen["rechazados"] == 4

    reporte_raw = aws_env.get_object(
        Bucket="reports-bucket-test", Key="validation-reports/camp-1/reporte_validacion.json"
    )["Body"].read()
    reporte = json.loads(reporte_raw)

    motivos = {item["motivo"] for item in reporte["detalle_rechazados"]}
    assert "Columnas vacías: TELEFONO" in motivos
    assert "Teléfono duplicado en el archivo" in motivos
    assert "Sin consentimiento vigente" in motivos
    assert "Registro inactivo" in motivos

    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    customer = dynamodb.Table("customers-table-test").get_item(Key={"ID_CLIENTE": "1000345"})["Item"]
    assert customer["telefono"] == "5215512345678"
    assert customer["whatsapp_enabled"] is True


def test_baja_previa_no_se_reactiva_con_nueva_carga(aws_env, monkeypatch):
    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    table = dynamodb.Table("customers-table-test")
    table.put_item(Item={"ID_CLIENTE": "1000345", "whatsapp_opt_out_at": "2026-06-01T00:00:00+00:00"})

    import_clients = load_function_module("import_clients")
    event = {
        "Records": [
            {"s3": {"bucket": {"name": "intake-bucket-test"}, "object": {"key": "incoming/camp-1/clientes.csv"}}}
        ]
    }
    import_clients.handler(event, None)

    customer = table.get_item(Key={"ID_CLIENTE": "1000345"})["Item"]
    assert customer.get("whatsapp_opt_out_at") == "2026-06-01T00:00:00+00:00"
    assert "telefono" not in customer
