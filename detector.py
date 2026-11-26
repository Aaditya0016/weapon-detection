import logging
import socket
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import cv2
from flask import current_app
from ultralytics import YOLO

from config import Config, BASE_DIR
from database import add_detection
from notifier import send_whatsapp_alert

log = logging.getLogger(__name__)

def _is_url_reachable(url: str, timeout: float = 2.0) -> tuple[bool, str]:
    """Test TCP connectivity before handing a URL to OpenCV to avoid blocking."""
    try:
        parsed = urlparse(url)
        host = parsed.hostname
        if not host:
            return False, f"Invalid camera URL format: {url}"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        with socket.create_connection((host, port), timeout=timeout):
            return True, ""
    except (socket.timeout, TimeoutError):
        return False, f"Connection timed out to {host}:{port}. Check phone Wi-Fi connection."
    except ConnectionRefusedError:
        return False, f"Connection refused by {host}:{port}. Ensure the camera app is streaming."
    except Exception as exc:
        return False, f"Could not reach {host}:{port} ({exc})"

class WeaponDetector:
    def __init__(self, app=None):
        self.app = app
        self.camera_index = Config.CAMERA_INDEX
        self.camera_url   = Config.CAMERA_URL          # phone / IP-cam stream URL (overrides index)
        self.camera_name  = Config.CAMERA_NAME
        self.model_path   = Path(Config.MODEL_PATH)
        if not self.model_path.is_absolute():
            self.model_path = BASE_DIR / self.model_path
        self.confidence_threshold = Config.CONFIDENCE_THRESHOLD
        self.target_names = {name.lower() for name in Config.TARGET_CLASS_NAMES}
        self.snapshot_dir = Config.SNAPSHOT_DIR
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

        self.model = None
        self.cap = None
        self.lock = threading.RLock()                  # RLock prevents deadlock on re-entrant calls
        self.running = False
        self.fps = 0.0
        self.last_frame_at = None
        self.last_error = None
        self._last_saved_by_class = {}
        self._last_saved_lock = threading.Lock()
        self._save_interval_seconds = 10.0  # event-log de-duplication — one entry per class per 10s

        try:
            if not self.model_path.exists():
                raise FileNotFoundError(
                    f"Model file not found: {self.model_path}. Set MODEL_PATH to a trained weapon model."
                )
            self.model = YOLO(str(self.model_path))
            log.info("Loaded YOLO model: %s; labels=%s", self.model_path, self.model.names)
        except Exception as exc:
            self.last_error = str(exc)
            log.exception("Could not load YOLO model")
            raise

    def open_camera(self):
        with self.lock:
            if self.cap is not None and self.cap.isOpened():
                return True

            # Phone / IP-cam URL takes priority over local camera index
            source = self.camera_url if self.camera_url else self.camera_index
            cap = cv2.VideoCapture(source)

            if isinstance(source, str):
                # For network streams: reduce internal buffer to 1 frame to stay live
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                log.info("Opening IP camera stream: %s", source)
            else:
                # Local webcam: request modest resolution for lower latency
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                log.info("Opening local camera index: %d", source)

            if not cap.isOpened():
                cap.release()
                label = f"stream {source}" if isinstance(source, str) else f"camera index {source}"
                self.last_error = f"Could not open {label}. Check the URL/index and that your phone is on the same WiFi network."
                log.error(self.last_error)
                return False

            self.cap = cap
            self.running = True
            self.last_error = None
            return True

    def switch_source(self, source, name=None) -> tuple[bool, str]:
        """
        Dynamically switch camera source between laptop webcam and phone/IP camera stream.
        Returns (success: bool, message: str).
        """
        with self.lock:
            old_index = self.camera_index
            old_url = self.camera_url
            old_name = self.camera_name

            target_index = old_index
            target_url = ""
            target_name = name

            if isinstance(source, str) and source.strip().isdigit():
                target_index = int(source.strip())
                target_url = ""
                target_name = name or f"Webcam (Cam {target_index})"
            elif isinstance(source, str) and source.strip():
                url = source.strip()
                if not url.startswith(("http://", "https://", "rtsp://")):
                    url = "http://" + url
                if ":8080" in url and not url.endswith(("/video", "/mjpeg", ".mjpg")):
                    url = url.rstrip("/") + "/video"
                elif ":4747" in url and not url.endswith(("/video", "/mjpeg")):
                    url = url.rstrip("/") + "/video"

                # Pre-flight reachability test to avoid blocking OpenCV forever
                reachable, err = _is_url_reachable(url)
                if not reachable:
                    log.warning("Camera URL not reachable: %s - %s", url, err)
                    return False, f"Cannot reach phone camera at {url}. {err} (Note: do not use 127.0.0.1; enter the Wi-Fi IP shown on your phone screen)"

                target_url = url
                target_name = name or "Mobile Camera"
            else:
                target_index = int(source) if isinstance(source, int) else 0
                target_url = ""
                target_name = name or f"Webcam (Cam {target_index})"

            # Safely release existing stream
            if self.cap is not None:
                try:
                    self.cap.release()
                except Exception:
                    pass
                self.cap = None

            self.camera_index = target_index
            self.camera_url = target_url
            self.camera_name = target_name

            log.info("Switching camera to: %s (%s)", self.camera_name, self.camera_url or self.camera_index)
            opened = self.open_camera()
            if not opened:
                # Revert to old source so stream doesn't die
                log.warning("New camera failed; reverting to %s", old_name)
                self.camera_index = old_index
                self.camera_url = old_url
                self.camera_name = old_name
                self.open_camera()
                return False, f"Could not stream from {target_url or target_index}. Reverted to {old_name}."

            return True, f"Successfully connected to {self.camera_name}"

    def camera_active(self):
        return bool(self.cap is not None and self.cap.isOpened() and self.running)

    def stats(self):
        return {
            "camera_active": self.camera_active(),
            "camera_name": self.camera_name,
            "camera_index": self.camera_index,
            "fps": round(self.fps, 1),
            "last_frame_at": self.last_frame_at,
            "error": self.last_error,
            "model_path": str(self.model_path),
        }

    def _is_target(self, class_name):
        return str(class_name).strip().lower() in self.target_names

    def _persist_event(self, frame, weapon_type, confidence):
        now = time.monotonic()
        with self._last_saved_lock:
            last = self._last_saved_by_class.get(weapon_type.lower(), 0.0)
            if now - last < self._save_interval_seconds:
                return
            self._last_saved_by_class[weapon_type.lower()] = now

        stamp = datetime.now().astimezone()
        filename = f"det_{stamp.strftime('%Y%m%d_%H%M%S_%f')}_{weapon_type.lower().replace(' ', '_')}.jpg"
        full_path = self.snapshot_dir / filename
        if not cv2.imwrite(str(full_path), frame):
            log.error("Could not write snapshot %s", full_path)
            return

        app = self.app
        if app is None:
            log.error("No Flask app attached; cannot save event to database")
            return

        def work():
            with app.app_context():
                try:
                    add_detection(weapon_type, confidence, filename)
                except Exception:
                    from database import db
                    db.session.rollback()
                    log.exception("Failed to write detection event")
                # Twilio runs in its own thread; detector does not wait for network I/O.
                try:
                    send_whatsapp_alert(weapon_type, confidence, str(full_path))
                except Exception:
                    log.exception("Notification worker failed")

        threading.Thread(target=work, daemon=True, name="weapon-alert").start()

    def _enhance_frame(self, frame):
        """
        Apply CLAHE (Contrast Limited Adaptive Histogram Equalization) to improve
        detection in low-light or low-contrast webcam footage.
        CLAHE works in LAB colour space to avoid colour distortion.
        """
        try:
            lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
            l = clahe.apply(l)
            lab = cv2.merge((l, a, b))
            return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        except Exception:
            return frame   # fall back to original if enhancement fails

    def process_frame(self, frame):
        start = time.perf_counter()

        # Enhance low-light / low-contrast frames before inference
        enhanced = self._enhance_frame(frame)

        results = self.model.predict(
            source=enhanced,
            conf=self.confidence_threshold,
            iou=0.5,          # balanced NMS — removes duplicate boxes without being too strict
            max_det=20,
            verbose=False,
            imgsz=640,
        )
        annotated = frame.copy()
        for result in results:
            names = result.names
            boxes = result.boxes
            if boxes is None:
                continue
            for box in boxes:
                cls_id = int(box.cls[0].item())
                confidence = float(box.conf[0].item())
                class_name = names.get(cls_id, str(cls_id)) if isinstance(names, dict) else names[cls_id]
                if not self._is_target(class_name):
                    continue
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 50, 255), 2)
                label = f"{class_name} {confidence * 100:.1f}%"
                cv2.putText(
                    annotated, label, (x1, max(22, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 50, 255), 2, cv2.LINE_AA
                )
                # Snapshot includes the annotated frame so the detection is visible in the log.
                self._persist_event(annotated, str(class_name), confidence)

        elapsed = max(time.perf_counter() - start, 1e-6)
        instant_fps = 1.0 / elapsed
        self.fps = instant_fps if not self.fps else (0.8 * self.fps + 0.2 * instant_fps)
        self.last_frame_at = datetime.now().astimezone().isoformat(timespec="seconds")
        cv2.putText(
            annotated, f"FPS: {self.fps:.1f}", (18, 32),
            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (40, 220, 120), 2, cv2.LINE_AA
        )
        cv2.putText(
            annotated, self.camera_name, (18, 62),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (240, 240, 240), 2, cv2.LINE_AA
        )
        return annotated

    def read_annotated_frame(self):
        if not self.open_camera():
            return None
        with self.lock:
            ok, frame = self.cap.read()
        if not ok or frame is None:
            self.last_error = "Camera frame read failed"
            return None
        try:
            return self.process_frame(frame)
        except Exception as exc:
            self.last_error = f"Inference error: {exc}"
            log.exception("Inference failed")
            return frame

    def generate_frames(self):
        while True:
            frame = self.read_annotated_frame()
            if frame is None:
                placeholder = self._placeholder_frame()
                ok, encoded = cv2.imencode(".jpg", placeholder)
                time.sleep(0.3)
            else:
                ok, encoded = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            if not ok:
                time.sleep(0.1)
                continue
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + encoded.tobytes() + b"\r\n")

    def _placeholder_frame(self):
        frame = cv2.imread(str(Config.BASE_DIR / "static" / "camera_unavailable.jpg"))
        if frame is None:
            frame = 255 * (0 * __import__("numpy").ones((480, 800, 3), dtype="uint8"))
        cv2.putText(frame, "Camera unavailable - check camera permissions", (30, 230),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 180), 2, cv2.LINE_AA)
        return frame

    def shutdown(self):
        self.running = False
        with self.lock:
            if self.cap is not None:
                self.cap.release()
                self.cap = None
