import logging
import os
from datetime import datetime, date
from functools import wraps

from flask import Flask, Response, jsonify, render_template, request, session, redirect, url_for, abort, send_from_directory
from sqlalchemy import func

from config import Config
from database import db, DetectionEvent, recent_detections
from detector import WeaponDetector
from notifier import get_notifier_status

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("ultralytics").setLevel(logging.WARNING)

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
    db.init_app(app)

    Config.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db.create_all()

    detector = WeaponDetector(app=app)
    app.extensions["weapon_detector"] = detector

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):                                   
            if not session.get("admin_authenticated"):
                if request.path.startswith("/api/"):
                    return jsonify({"error": "authentication_required"}), 401
                return redirect(url_for("login", next=request.path))
            return fn(*args, **kwargs)
        return wrapper

    @app.get("/login")
    def login():
        return render_template("login.html", error=None)

    @app.post("/login")
    def login_post():
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if (username == app.config["ADMIN_USERNAME"] and
                password == app.config["ADMIN_PASSWORD"]):
            session.clear()
            session["admin_authenticated"] = True
            return redirect(request.args.get("next") or url_for("index"))
        return render_template("login.html", error="Invalid username or password"), 401

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def index():
        return render_template(
            "index.html",
            camera_name=app.config["CAMERA_NAME"],
            confidence_pct=int(app.config["CONFIDENCE_THRESHOLD"] * 100),
        )

    @app.get("/video_feed")
    @login_required
    def video_feed():
        return Response(
            detector.generate_frames(),
            mimetype="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"},
        )

    @app.get("/api/events")
    @login_required
    def api_events():
        events = recent_detections(app.config["MAX_RECENT_EVENTS"])
        return jsonify({"events": [event.to_dict() for event in events]})

    @app.post("/api/events/<int:event_id>/acknowledge")
    @login_required
    def acknowledge(event_id):
        event = db.session.get(DetectionEvent, event_id)
        if event is None:
            return jsonify({"error": "event_not_found"}), 404
        event.is_acknowledged = True
        db.session.commit()
        return jsonify({"ok": True, "event": event.to_dict()})

    @app.get("/api/snapshots/<path:filename>")
    @login_required
    def snapshot(filename):
        # Prevent path traversal; serve only files in the configured snapshot folder.
        return send_from_directory(app.config["SNAPSHOT_DIR"], filename, as_attachment=False)

    @app.get("/snapshots/<path:filename>")
    @login_required
    def public_snapshot(filename):
        # Authenticated browser endpoint. Configure PUBLIC_BASE_URL only if the
        # snapshot endpoint is reachable by Twilio over public HTTPS.
        return send_from_directory(app.config["SNAPSHOT_DIR"], filename, as_attachment=False)

    @app.post("/api/settings/camera")
    @login_required
    def api_set_camera():
        payload = request.get_json(silent=True) or request.form.to_dict()
        source = payload.get("source", "").strip()
        name = payload.get("name", "").strip() or None
        ok, msg = detector.switch_source(source, name=name)
        if not ok:
            return jsonify({"ok": False, "error": msg, "camera": detector.stats()}), 400
        return jsonify({"ok": True, "message": msg, "camera": detector.stats()})

    @app.post("/api/twilio/test")
    @login_required
    def api_twilio_test():
        from notifier import send_whatsapp_alert
        success = send_whatsapp_alert("Security Test", 0.98, None)
        return jsonify({"ok": success, "status": get_notifier_status()})

    @app.get("/api/stats")
    @login_required
    def api_stats():
        today = date.today()
        start = datetime.combine(today, datetime.min.time())
        end = datetime.combine(today, datetime.max.time())
        total_today = db.session.query(func.count(DetectionEvent.id)).filter(
            DetectionEvent.timestamp >= start, DetectionEvent.timestamp <= end
        ).scalar() or 0
        return jsonify({
            "total_alerts_today": total_today,
            "camera": detector.stats(),
            "twilio": get_notifier_status(),
        })

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    return app

app = create_app()

if __name__ == "__main__":
    # Threaded server is suitable for local demo only. Use a production WSGI server
    # and a reverse proxy with HTTPS for deployment; protect the dashboard.
    try:
        app.run(host="127.0.0.1", port=5000, threaded=True, debug=False)
    finally:
        app.extensions["weapon_detector"].shutdown()
