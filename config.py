import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default

def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default

class Config:
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-only-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{(BASE_DIR / 'weapon_events.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    TWILIO_WHATSAPP_NUMBER = os.getenv(
        "TWILIO_WHATSAPP_NUMBER", "whatsapp:+17372508034"
    ).strip()
    ALERT_RECIPIENT_WHATSAPP = os.getenv("ALERT_RECIPIENT_WHATSAPP", "").strip()
    TWILIO_CONTENT_SID = os.getenv("TWILIO_CONTENT_SID", "").strip()

    MODEL_PATH = os.getenv("MODEL_PATH", "best.pt").strip()
    CONFIDENCE_THRESHOLD = max(0.0, min(1.0, _float_env("CONFIDENCE_THRESHOLD", 0.40)))
    ALERT_COOLDOWN_SECONDS = max(0, _int_env("ALERT_COOLDOWN_SECONDS", 30))
    CAMERA_INDEX = _int_env("CAMERA_INDEX", 0)
    # Optional: set CAMERA_URL to an IP-cam / phone stream URL to override CAMERA_INDEX.
    # Examples:
    #   IP Webcam (Android) : http://192.168.1.5:8080/video
    #   DroidCam            : http://192.168.1.5:4747/video
    #   RTSP stream         : rtsp://192.168.1.5:8080/h264_pcm.sdp
    CAMERA_URL = os.getenv("CAMERA_URL", "").strip()
    CAMERA_NAME = os.getenv("CAMERA_NAME", f"Laptop Webcam (Cam {_int_env('CAMERA_INDEX', 0)})")
    SNAPSHOT_DIR = BASE_DIR / os.getenv("SNAPSHOT_DIR", "static/snapshots")
    PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")

    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "change-this-password")

    # Names must match the class labels in your custom-trained model.
    TARGET_CLASS_NAMES = {
        "gun", "pistol", "handgun", "firearm", "rifle", "knife", "weapon", "grenade"
    }
    MAX_RECENT_EVENTS = 50
