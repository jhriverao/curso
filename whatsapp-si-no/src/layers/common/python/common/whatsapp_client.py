"""Cliente mínimo de WhatsApp Cloud API (Anexo B del manual). Sin dependencias externas (urllib)."""
import json
import urllib.error
import urllib.request

GRAPH_VERSION = "v20.0"


class WhatsAppApiError(Exception):
    def __init__(self, status_code: int, error_code: str | None, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message

    @property
    def is_retryable(self) -> bool:
        """Timeout/429/5xx son reintentables; el resto se trata como error definitivo (sección 10.2)."""
        return self.status_code == 429 or self.status_code >= 500


def send_template_message(
    *,
    access_token: str,
    phone_number_id: str,
    to_phone_e164: str,
    template_name: str,
    language_code: str,
    body_parameters: list[str],
    correlation_token: str,
) -> str:
    """Envía la plantilla con botones SI/NO y retorna el wamid asignado por Meta."""
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone_e164,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": value} for value in body_parameters],
                },
                {
                    "type": "button",
                    "sub_type": "quick_reply",
                    "index": "0",
                    "parameters": [{"type": "payload", "payload": f"SI|{correlation_token}"}],
                },
                {
                    "type": "button",
                    "sub_type": "quick_reply",
                    "index": "1",
                    "parameters": [{"type": "payload", "payload": f"NO|{correlation_token}"}],
                },
            ],
        },
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            body = json.loads(response.read().decode("utf-8"))
            return body["messages"][0]["id"]
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            error_body = json.loads(raw).get("error", {})
        except json.JSONDecodeError:
            error_body = {}
        raise WhatsAppApiError(
            status_code=exc.code,
            error_code=str(error_body.get("code", "")),
            message=error_body.get("message", raw),
        ) from exc
