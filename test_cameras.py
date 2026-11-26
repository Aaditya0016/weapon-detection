
import cv2

CAMERA_INDEX = 1

cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

if not cap.isOpened():
    print("ERROR: Could not open DroidCam.")
    raise SystemExit(1)

print("Camera opened. Press Q to quit.")

while True:
    ok, frame = cap.read()

    if not ok or frame is None:
        print("ERROR: No frame received.")
        break

    print("Frame shape:", frame.shape, end="\r")

    cv2.imshow("Moto G54 - Raw Camera Test", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()