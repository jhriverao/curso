# WhatsApp SI/NO — WhatsApp Cloud API + AWS Serverless

Implementación de referencia del *Manual de Implementación y Operación —
Mensajería WhatsApp con respuestas SI/NO* (v1.0, 28/07/2026): permite crear
una campaña con una sola pregunta cerrada, cargar clientes por CSV, enviar
una plantilla de WhatsApp con botones SI/NO, recibir y clasificar las
respuestas, y cerrar la campaña generando reportes operativos y gerenciales.

## Arquitectura

```
Operador → S3 (incoming/) → Lambda import_clients → DynamoDB Customers
                                                    → S3 (reporte de validación)

Operador → API /campaigns            → Lambda create_campaign  → DynamoDB Campaigns
Operador → API /campaigns/{id}/authorize → Lambda authorize_send → SQS (FIFO) → Lambda send_message → WhatsApp Cloud API

WhatsApp Cloud API → API Gateway /webhook → Lambda webhook → DynamoDB (WebhookEvents, OutboundMessages, InboundResponses, Customers)

EventBridge (programado) → Lambda close_campaign → Lambda generate_report → S3 (reportes finales)
```

Componentes AWS: S3, Lambda, SQS (FIFO + DLQ), API Gateway, DynamoDB,
EventBridge, Secrets Manager, CloudWatch, WAF — sin servidores permanentes,
conforme a la sección 5 del manual.

## Estructura del repositorio

```
template.yaml                  Infraestructura como código (AWS SAM)
src/layers/common/python/common/  Capa compartida: normalización, modelos de
                                   estado, costos, DynamoDB, Secrets Manager,
                                   cliente de WhatsApp Cloud API, firma webhook
functions/                     Una carpeta por función Lambda (app.py)
tests/                         Pruebas unitarias e de integración (pytest + moto)
samples/clientes_ejemplo.csv   Formato de carga (Anexo A)
docs/DEPLOY.md                 Guía de despliegue y ciclo de vida de campaña
```

## Reglas de negocio implementadas

- **Normalización de respuestas** (Anexo C): "Sí", "SI", "si." → `SI`;
  "No", "NO!" → `NO`; cualquier otro texto → `INVALIDA`.
- **Precedencia de estados** (sección 9.4): un estado técnico inferior
  (p. ej. `DELIVERED`) nunca sobrescribe uno superior ya registrado
  (`READ`). `FAILED` es terminal.
- **Primera respuesta oficial** (sección 3.2): la primera respuesta SI/NO
  válida fija el resultado; las siguientes se auditan en `InboundResponses`
  sin sobrescribir.
- **Asociación de respuestas** (sección 9.3): `correlation_token` del botón →
  contexto del mensaje citado → último mensaje pendiente del mismo teléfono →
  marcado para revisión manual.
- **Clasificación al cierre** (sección 6.2): `RESPONDIO_SI`, `RESPONDIO_NO`,
  `LEIDO_SIN_RESPUESTA`, `ENTREGADO_SIN_LECTURA_CONFIRMADA`, `NO_ENTREGADO`,
  `ENVIO_SIN_CONFIRMACION`, `PENDIENTE`.
- **Idempotencia del webhook** (caso T09): cada evento crudo se guarda con un
  hash como clave antes de procesarse; los duplicados se descartan.
- **Autorización de envío como acción independiente** (sección 8.3): cargar
  el CSV nunca dispara mensajes; se requiere una llamada explícita con
  responsable identificado y confirmación de presupuesto.
- **Opt-out inmediato** (sección 3.5): cualquier palabra de baja detectada en
  una respuesta de texto bloquea al cliente para campañas futuras.

Ver `docs/DEPLOY.md` para la guía de despliegue paso a paso y el ciclo de
vida completo de una campaña.

## Pruebas

```bash
pip install -r requirements-dev.txt
pytest -q
```
