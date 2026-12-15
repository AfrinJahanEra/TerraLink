"""The n8n webhook that sends a resident's WhatsApp update (n8n/README.md, "WhatsApp").

TerraLink never holds a WhatsApp token: it hands n8n the number and the text the manager approved, with a shared secret
in a header, and n8n's "TerraLink WhatsApp" workflow sends it through the WhatsApp Business Cloud API."""

import httpx

SECRET_HEADER = "X-TerraLink-Secret"
TIMEOUT_SECONDS = 15.0


class WhatsAppRejected(Exception):
    """n8n (or WhatsApp behind it) refused the message. Sending it again would not help."""


class WhatsAppFailed(Exception):
    """n8n could not be reached or was busy. Worth another try later."""


class N8nWhatsApp:
    def __init__(self, url: str, secret: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self.url = url.strip()
        self.secret = secret.strip()
        self._transport = transport  # tests hand in a fake

    @classmethod
    def from_settings(cls, settings) -> "N8nWhatsApp":
        return cls(settings.n8n_whatsapp_webhook_url, settings.n8n_webhook_secret)

    @property
    def configured(self) -> bool:
        return self.url.startswith(("https://", "http://")) and len(self.secret) >= 16

    async def send(self, *, to: str, text: str, report_id: str) -> dict:
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=TIMEOUT_SECONDS) as client:
                response = await client.post(
                    self.url,
                    json={"to": to, "text": text, "report_id": report_id},
                    headers={SECRET_HEADER: self.secret},
                )
        except httpx.HTTPError as error:
            raise WhatsAppFailed(f"n8n could not be reached: {type(error).__name__}") from error
        if response.status_code in (408, 429) or response.status_code >= 500:
            raise WhatsAppFailed(f"n8n answered {response.status_code}")
        if response.status_code >= 400:
            raise WhatsAppRejected(f"n8n refused the message ({response.status_code}): {response.text[:200]}")
        try:
            return response.json() if response.content else {}
        except ValueError:
            return {}
