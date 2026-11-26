# Sentinel Vision — local webcam weapon-detection demo

A modular Flask + OpenCV + Ultralytics YOLO + SQLite + Twilio WhatsApp project. It is intended as an academic prototype and decision-support tool, not a safety-certified security product.

## Pretrained weapon model (YOLOv8)

This project is configured to load a compatible Ultralytics YOLO weights file named `best.pt` from the project root. A public community repository, [GingerBrains/object-detection](https://github.com/GingerBrains/object-detection), publishes a YOLOv8 weapon-detection checkpoint and describes classes such as grenade, gun, knife, pistol, handgun, and rifle. It is a third-party academic/community model, not an official or safety-certified detector. Review the repository's GPL-3.0 license before redistribution.

### Download the checkpoint on Windows

Open the VS Code PowerShell terminal in this project folder (the folder containing `app.py`) and run:

```powershell
Invoke-WebRequest -Uri "https://github.com/GingerBrains/object-detection/raw/refs/heads/main/best.pt" -OutFile "best.pt"
```

If that URL fails, open the repository above, click `best.pt`, then choose **Download raw file**. Save it in the same folder as `app.py`.

Your `.env` should contain:

```dotenv
MODEL_PATH=best.pt
```

The app loads the model with Ultralytics and filters detections to weapon-related labels. Check the model's reported class names at startup and test it on sample images/video before using the webcam. Accuracy depends on the model's training data and camera conditions; false positives and missed detections are possible. This is an academic prototype, not a safety-certified security product.

## 1. Requirements

- Python 3.10+ (Python 3.11 is a good choice)
- A laptop webcam or USB webcam accessible as OpenCV camera index `0`
- A trained Ultralytics YOLO `.pt` weights file
- Twilio account with WhatsApp Sandbox or an approved WhatsApp sender

## 2. Install

```bash
cd weapon_detection_system
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# macOS/Linux:
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt
```

Copy `.env.example` to `.env`, then edit the values. Do not commit `.env` or share its Twilio token.

```bash
# Windows PowerShell
Copy-Item .env.example .env
# macOS/Linux
cp .env.example .env
```

Set `MODEL_PATH=best.pt` and put your trained weights in the project root, or set `MODEL_PATH` to an absolute path.

## 3. Obtain/train a weapon model

- Do not assume `yolov8n.pt` is a weapon detector. It is a generic pretrained model.
- For a custom model, prepare a labelled object-detection dataset with weapon bounding boxes in YOLO format, split into train/validation sets, and create a dataset YAML file. Use data you are permitted to use and avoid collecting identifiable people unnecessarily.
- Example training command after installing Ultralytics and creating `weapon_data.yaml`:
  ```bash
  yolo detect train model=yolov8n.pt data=weapon_data.yaml epochs=100 imgsz=640
  ```
- The best weights are commonly written under `runs/detect/train/weights/best.pt`; copy them to this folder or point `MODEL_PATH` there.
- Verify the trained model's class names. They must match `TARGET_CLASS_NAMES` in `config.py`, or update that set to your dataset labels.
- If you only want to test the UI before obtaining a weapon model, use a compatible custom model path; this app fails fast if the model file is missing rather than pretending a generic model can detect weapons.

## 4. Configure Twilio WhatsApp

1. In the Twilio Console, open **Messaging → Try it out → Send a WhatsApp message** / WhatsApp Sandbox.
2. Follow the displayed join instructions from the phone that will receive alerts. A recipient must join the sandbox before it can receive messages.
3. Put the account SID and Auth Token in `.env`.
4. Set `TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886` for the standard sandbox sender shown in Twilio (use the exact sender Twilio displays).
5. Set `ALERT_RECIPIENT_WHATSAPP=whatsapp:+<country-code><number>`.
6. Keep `PUBLIC_BASE_URL` blank for text-only messages. To attach a snapshot, host the app behind a public HTTPS URL reachable by Twilio and set `PUBLIC_BASE_URL` to that origin. Twilio cannot fetch `localhost`, a private LAN IP, or a local filesystem path. The snapshot route in this demo is admin-authenticated, so a public Twilio media fetch will not be able to access it without a deliberate media-serving design. For production media attachments, create a separate signed, expiring media URL or object-storage URL; do not expose the entire snapshot folder publicly.
7. WhatsApp sandbox/business messaging windows, template rules, sender approval, and regional policies can affect delivery. Twilio API acceptance is not proof that the handset received the message.

Cooldown is per weapon class and process-local. A detection snapshot/event is de-duplicated for three seconds per class, while WhatsApp notifications are throttled for `ALERT_COOLDOWN_SECONDS`. For multi-worker production deployments, use Redis/shared storage for cooldown state.

## 5. Run locally

```bash
python app.py
```

Open `http://127.0.0.1:5000`. Sign in with `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`. Change the demo credentials and `FLASK_SECRET_KEY` before use.

On Windows/macOS, grant camera permission to the terminal/Python process. If camera index 0 is not the desired device, try `CAMERA_INDEX=1`. Close other applications that may have locked the webcam.

## API routes

- `GET /video_feed` — authenticated multipart MJPEG stream
- `GET /api/events` — latest 50 events
- `POST /api/events/<id>/acknowledge` — mark event acknowledged
- `GET /api/snapshots/<filename>` — authenticated snapshot image
- `GET /api/stats` — today's event count, camera stats, and last Twilio status
- `GET /health` — basic process health check

## Security and production checklist

- Do not deploy Flask's development server to the public internet. Use Gunicorn/uWSGI or another production WSGI server behind HTTPS.
- Add proper password hashing, CSRF protection, account lockout, secure cookie flags, secret rotation, structured audit logs, and authorization policies before production.
- Keep `.env`, model weights, snapshots, and the SQLite database out of source control; add retention/deletion controls for images.
- Restrict access to the dashboard and snapshots. Obtain required consent and comply with local surveillance, privacy, and data-retention rules.
- Monitor camera disconnects and process restarts. A multi-client MJPEG endpoint can currently cause each client to request frames from the same camera; for production, use a dedicated capture/inference worker that publishes the latest annotated frame to all clients.
- Validate detections with representative test footage before relying on alerts. Do not automatically dispatch police or take consequential action from a model prediction alone.
