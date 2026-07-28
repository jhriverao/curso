"""Acceso a las tablas DynamoDB (sección 9.1 del manual). Nombres de tabla vía variables de entorno."""
import os
from functools import lru_cache

import boto3

_dynamodb = boto3.resource("dynamodb")


@lru_cache(maxsize=None)
def _table(env_var: str):
    name = os.environ[env_var]
    return _dynamodb.Table(name)


def customers_table():
    return _table("CUSTOMERS_TABLE")


def campaigns_table():
    return _table("CAMPAIGNS_TABLE")


def outbound_messages_table():
    return _table("OUTBOUND_MESSAGES_TABLE")


def inbound_responses_table():
    return _table("INBOUND_RESPONSES_TABLE")


def webhook_events_table():
    return _table("WEBHOOK_EVENTS_TABLE")
