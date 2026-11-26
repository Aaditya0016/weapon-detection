"""Twilio WhatsApp notifications with template & freeform fallback and cooldown.

A public HTTPS URL is required for Twilio to fetch snapshot media. Local file paths
are never sent as media URLs.
"""
import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from flask import current_app
from twilio.rest import Client

log = logging.getLogger(__name__)
_lock = threading.Lock()
_last_sent_by_weapon: dict[str, float] = {}
_last_send_status = {"ok": False, "message": "Ready (monitoring)", "updated_at": None}

def get_notifier_status():
    return dict(_last_send_status)

def _set_status(ok: bool, message: str):
    _last_send_status.update(
        ok=ok, message=message[:240], updated_at=datetime.now().astimezone().isoformat(timespec="seconds")
    )

def send_whatsapp_alert(weapon_type: str, confidence: float, snapshot_path: str | None = None):
    """Send one alert if this weapon class is outside the configured cooldown."""
    app = current_app._get_current_object()
    with app.app_context():
        cfg = app.config
        sid = cfg.get("TWILIO_ACCOUNT_SID", "")
        token = cfg.get("TWILIO_AUTH_TOKEN", "")
        sender = cfg.get("TWILIO_WHATSAPP_NUMBER", "").strip()
        recipient = cfg.get("ALERT_RECIPIENT_WHATSAPP", "").strip()
        content_sid = cfg.get("TWILIO_CONTENT_SID", "").strip()
        cooldown = int(cfg.get("ALERT_COOLDOWN_SECONDS", 30))
        now = time.monotonic()

        # Format recipient with whatsapp: if needed
        if sender.startswith("whatsapp:") and not recipient.startswith("whatsapp:"):
            recipient = f"whatsapp:{recipient}"

        if not (sid and token and sender and recipient):
            _set_status(False, "Twilio credentials/sender/recipient are not configured")
            log.warning("WhatsApp alert skipped: Twilio settings are incomplete.")
            return False

        key = weapon_type.strip().lower()
        with _lock:
            last = _last_sent_by_weapon.get(key, 0.0)
            if now - last < cooldown:
                log.info("WhatsApp cooldown active for class %s", key)
                return False
            # Reserve the cooldown before sending so parallel frames cannot spam.
            _last_sent_by_weapon[key] = now

        timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
        body = (
            "[ALERT] WEAPON DETECTED!\n"
            f"Type: {weapon_type.upper()}\n"
            f"Confidence: {confidence * 100:.2f}%\n"
            f"Timestamp: {timestamp}\n"
            f"Source: {cfg.get('CAMERA_NAME', 'Laptop Webcam (Cam 0)')}"
        )
        media_url = None
        public_base = cfg.get("PUBLIC_BASE_URL", "")
        if public_base and snapshot_path:
            filename = Path(snapshot_path).name
            media_url = f"{public_base}/snapshots/{quote(filename)}"

        try:
            client = Client(sid, token)
            if content_sid:
                # Twilio Content Template mode
                kwargs = {
                    "from_": sender,
                    "to": recipient,
                    "content_sid": content_sid,
                    "content_variables": json.dumps({
                        "1": weapon_type.upper(),
                        "2": f"{confidence * 100:.1f}% ({timestamp})"
                    })
                }
            else:
                kwargs = {"from_": sender, "body": body, "to": recipient}
                if media_url:
                    kwargs["media_url"] = [media_url]

            message = client.messages.create(**kwargs)
            _set_status(True, f"WhatsApp alert sent successfully (SID: {message.sid})")
            log.info("WhatsApp alert submitted to Twilio: %s", message.sid)
            return True
        except Exception as exc:
            # Permit retry after failure instead of locking the class out for the cooldown.
            with _lock:
                _last_sent_by_weapon.pop(key, None)
            err_msg = str(exc)
            if "ContentSid Required" in err_msg or "21654" in err_msg:
                user_friendly = "Twilio Trial requires template SID: set TWILIO_CONTENT_SID in .env from Twilio Console"
                _set_status(False, user_friendly)
                log.error("Twilio WhatsApp Error: %s -> %s", err_msg, user_friendly)
            elif "21620" in err_msg or "21614" in err_msg:
                user_friendly = "WhatsApp session expired: send 'join twilio-trial' on WhatsApp to +1 737 250 8034"
                _set_status(False, user_friendly)
            else:
                _set_status(False, f"Twilio: {err_msg[:120]}")
                log.exception("Failed to send WhatsApp alert")
            return False
