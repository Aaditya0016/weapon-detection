from ultralytics import YOLO

model = YOLO("threat_best.pt")

results = model.train(
    data="c:/Users/Aadit/OneDrive/anti/weapon_detection_system/finetune_data/data.yaml",
    epochs=15,
    imgsz=640,
    batch=8,
    workers=2,
    lr0=0.001,
    project="c:/Users/Aadit/OneDrive/anti/weapon_detection_system/runs_finetune",
    name="v1",
    exist_ok=True,
    verbose=True
)

print("Training finished!")
