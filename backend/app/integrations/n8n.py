"""Optional, server-to-server n8n event delivery. Failures never block BriefReady."""
import json
import os
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

def notify_n8n(event: str, payload: dict) -> dict:
    url = os.getenv("N8N_BRIEFREADY_WEBHOOK_URL", "").strip()
    if not url:
        return {"configured": False, "delivered": False, "reason": "not_configured"}
    body = json.dumps({"event": event, **payload}, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    secret = os.getenv("N8N_BRIEFREADY_WEBHOOK_SECRET", "")
    if secret:
        headers["X-BriefReady-Secret"] = secret
    request = Request(url, data=body, headers=headers, method="POST")
    try:
        with urlopen(request, timeout=5) as response:
            if 200 <= response.status < 300:
                return {"configured": True, "delivered": True}
            return {"configured": True, "delivered": False, "reason": "non_success_status"}
    except (URLError, HTTPError, TimeoutError, ValueError):
        return {"configured": True, "delivered": False, "reason": "delivery_failed"}
