# Despliegue y operación

Implementación en código del *Manual de Implementación y Operación — Mensajería
WhatsApp con respuestas SI/NO mediante WhatsApp Cloud API y AWS* (v1.0,
28/07/2026). Este documento cubre las Fases 6-11 del manual (infraestructura,
desarrollo, pruebas, piloto y producción). Las Fases 1-5 (definición del caso
de uso, consentimiento, número de WhatsApp, cuenta de Meta y plantilla
aprobada) son pasos organizacionales/manuales que deben completarse **antes**
de desplegar este código: no pueden automatizarse porque requieren cuentas,
aprobaciones legales y decisiones de negocio reales.

## Prerrequisitos (Fases 1-5 del manual)

- Cuenta de AWS propia de la organización, con MFA en el usuario raíz y
  presupuesto/alertas configurados (Fase 6, pasos 32-33).
- Portafolio empresarial de Meta, WABA, número empresarial verificado y
  plantilla `confirmacion_cliente_si_no` en estado **APPROVED** (Fase 4-5).
- Aviso de privacidad y validación jurídica del consentimiento (sección 4.1).
- AWS SAM CLI y Python 3.12 instalados localmente.

## 1. Instalar dependencias de desarrollo y ejecutar pruebas

```bash
pip install -r requirements-dev.txt
pytest -q
```

Las pruebas cubren la normalización SI/NO (Anexo C), la normalización de
teléfonos, la validación de firma del webhook, la precedencia de estados
(sección 9.4) y la clasificación de resultados (sección 6.2), usando `moto`
para simular DynamoDB/S3/Secrets Manager — no requieren credenciales reales
de AWS.

## 2. Construir y desplegar la infraestructura

```bash
sam build
sam deploy --guided \
  --parameter-overrides Stage=dev OrgName="Mi Organización" AlarmEmail=ops@miorg.com
```

En el primer despliegue, `sam deploy --guided` genera `samconfig.toml` (no se
versiona, ver `.gitignore`) con la región, el stack name y si se confirman
cambios de IAM antes de aplicarlos.

Recursos creados (sección 5.1 del manual): buckets S3 de entrada/reportes,
tablas DynamoDB, colas SQS FIFO (envío + fallidos), funciones Lambda, API
Gateway con WAF asociado, EventBridge (cierre programado cada 15 min por
defecto), Secrets Manager y alarmas CloudWatch.

## 3. Cargar las credenciales reales de WhatsApp

El stack crea el secreto con valores `REEMPLAZAR`. Sustitúyelos por los
valores reales obtenidos en la Fase 4 (paso 24):

```bash
aws secretsmanager put-secret-value \
  --secret-id whatsapp-si-no/dev/whatsapp-credentials \
  --secret-string '{"access_token":"...","app_secret":"...","verify_token":"...","phone_number_id":"..."}'
```

Nunca subas estos valores al repositorio ni los incluyas en variables de
entorno de CloudFormation (regla de la sección 10.1).

## 4. Configurar el webhook en Meta

Toma la URL de salida `ApiUrl` (`sam list stack-outputs`) y regístrala en el
panel de la app de Meta como `https://.../dev/webhook`, usando el
`verify_token` cargado en el paso anterior. Meta llamará primero al método
GET para verificar (`hub.challenge`).

## 5. Ciclo de vida de una campaña

1. **Crear campaña** (Fase 8.2):

   ```bash
   curl -X POST "$API_URL/campaigns" -H "Content-Type: application/json" -d '{
     "nombre": "Confirmación de servicio julio 2026",
     "pregunta": "¿Confirma que desea continuar recibiendo el servicio?",
     "plantilla_nombre": "confirmacion_cliente_si_no",
     "fecha_limite": "2026-08-01T12:00:00+00:00",
     "responsable": "Área de Negocio"
   }'
   ```

2. **Cargar el CSV** (Anexo A) al bucket de entrada, en la ruta
   `incoming/{campaign_id}/clientes.csv`. Esto dispara `import_clients`, que
   valida, deduplica y genera `validation-reports/{campaign_id}/reporte_validacion.json`
   en el bucket de reportes — **no envía mensajes**.

3. **Revisar el reporte de validación** y, si procede, **autorizar el envío**
   (sección 8.3, acción independiente y auditada):

   ```bash
   curl -X POST "$API_URL/campaigns/{campaign_id}/authorize" \
     -H "Content-Type: application/json" \
     -d '{"autorizado_por": "Nombre del responsable", "confirmar_presupuesto": true}'
   ```

   La respuesta incluye el costo máximo estimado de Meta y el rango de AWS
   (sección 12) antes de que se encole ningún mensaje.

4. **Monitorear** vía CloudWatch (logs y alarmas) y la tabla
   `OutboundMessages`.

5. **Cierre y clasificación**: automático al vencer `fecha_limite` (barrido
   EventBridge cada 15 min), o manual invocando la función
   `whatsapp-si-no-close-campaign-<stage>` con `{"campaign_id": "..."}`.

6. **Descargar reportes**: `final-reports/{campaign_id}/reporte_operativo.csv`
   y `reporte_gerencial.xlsx` en el bucket de reportes (sección 9.2).

## 6. Cancelación de campaña (sección 8.6)

No hay endpoint HTTP dedicado en esta primera entrega: se marca manualmente
el `campaign_id` en `CampaignsTable` con `estado = CANCELLED` y se detiene el
envío de nuevos mensajes vaciando/eliminando los pendientes en la cola SQS
antes de que `send_message` los procese, conservando los ya enviados y
procesando los webhooks pendientes para no perder trazabilidad.

## Limitaciones de esta entrega

- No incluye una interfaz web para el "usuario no técnico" descrita en la
  sección 8 — la operación es vía API/CLI/consola de AWS. Es el siguiente
  paso natural (frontend ligero sobre estos mismos endpoints).
- La revisión manual de respuestas ambiguas (sección 9.3, punto 4) se
  registra en `InboundResponses.requiere_revision_manual` pero no dispara
  notificación automática todavía.
- El presupuesto AWS (`AWS::Budgets::Budget`) y la rotación automática de
  secretos no están incluidos en el template; se gestionan a nivel de cuenta
  según la política de la organización (sección 4.3).
