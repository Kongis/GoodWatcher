import logging
import os
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests
from dotenv import load_dotenv

load_dotenv()
WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL")
if not WEBHOOK_URL:
    sys.exit("Unable to load DISCORD_WEBHOOK_URL from .env file (copy .env.example to .env and fill it in)")

COLOR_START = 0x3498DB      # modrá
COLOR_ERROR = 0xE74C3C      # červená

MAX_DETAIL = 3900           # Discord dovolí v popisu embedu 4096 znaků
MAX_RETRY_AFTER = 30

logger = logging.getLogger(__name__)
# urllib3 na úrovni DEBUG zapisuje do logu cestu webhooku i s tokenem
logging.getLogger("urllib3").setLevel(logging.INFO)


def redact(text) -> str:
    """Odstraní z textu webhook URL, token v ní opravňuje k psaní do kanálu."""
    text = str(text)
    path = urlsplit(WEBHOOK_URL).path
    for secret in (WEBHOOK_URL, path, path.rstrip("/").rsplit("/", 1)[-1]):
        if len(secret) > 1:
            text = text.replace(secret, "<webhook>")
    return text


def _retry_after(resp) -> float:
    try:
        return max(0.0, min(float(resp.headers.get("Retry-After", 1)), MAX_RETRY_AFTER))
    except ValueError:
        return 1.0


def send(embed: dict) -> bool:
    """Pošle embed na Discord. Nikdy nevyhodí výjimku, selhání jen zaloguje."""
    embed = {
        **embed,
        "footer": {"text": "GoodWatcher"},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    try:
        resp = requests.post(WEBHOOK_URL, json={"embeds": [embed]}, timeout=10)
        if resp.status_code == 429:
            time.sleep(_retry_after(resp))
            resp = requests.post(WEBHOOK_URL, json={"embeds": [embed]}, timeout=10)
    except Exception as e:
        logger.error("Discord notifikaci se nepodařilo odeslat: %s", redact(e))
        return False

    if not resp.ok:
        logger.error("Discord notifikaci odmítl: %s %s", resp.status_code, redact(resp.text[:500]))
    return resp.ok


def notify_start(watchers: int, wait_time: int) -> bool:
    return send({
        "title": "🚀 GoodWatcher byl spuštěn",
        "color": COLOR_START,
        "fields": [
            {"name": "Aktivní watchery", "value": str(watchers), "inline": True},
            {"name": "Interval", "value": f"{wait_time} s", "inline": True},
        ],
    })


def notify_error(where: str, detail) -> bool:
    detail = redact(detail).replace("```", "'''").strip() or "(bez podrobností)"
    if len(detail) > MAX_DETAIL:
        detail = detail[:MAX_DETAIL] + "\n…"
    return send({
        "title": f"⚠️ Chyba: {where}"[:256],
        "description": f"```\n{detail}\n```",
        "color": COLOR_ERROR,
    })
