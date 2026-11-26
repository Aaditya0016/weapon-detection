from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import desc

db = SQLAlchemy()

def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class DetectionEvent(db.Model):
    __tablename__ = "detection_events"

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, nullable=False, default=utc_now, index=True)
    weapon_type = db.Column(db.String(80), nullable=False, index=True)
    confidence = db.Column(db.Float, nullable=False)
    snapshot_filename = db.Column(db.String(255), nullable=True)
    is_acknowledged = db.Column(db.Boolean, nullable=False, default=False, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(timespec="seconds") + "Z",
            "weapon_type": self.weapon_type,
            "confidence": round(float(self.confidence), 4),
            "snapshot_filename": self.snapshot_filename,
            "snapshot_url": (
                f"/snapshots/{self.snapshot_filename}" if self.snapshot_filename else None
            ),
            "is_acknowledged": bool(self.is_acknowledged),
            "status": "acknowledged" if self.is_acknowledged else "unread",
        }

def add_detection(weapon_type: str, confidence: float, snapshot_filename: str | None):
    event = DetectionEvent(
        weapon_type=weapon_type,
        confidence=float(confidence),
        snapshot_filename=snapshot_filename,
    )
    db.session.add(event)
    db.session.commit()
    return event

def recent_detections(limit: int = 50):
    return DetectionEvent.query.order_by(desc(DetectionEvent.timestamp)).limit(limit).all()
