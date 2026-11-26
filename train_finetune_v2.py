from ultralytics import YOLO

model = YOLO("c:/Users/Aadit/OneDrive/anti/threat_best.pt")

results = model.train(
    data="c:/Users/Aadit/OneDrive/anti/weapon_detection_system/finetune_data_v2/data.yaml",
    epochs=15,
    imgsz=640,
    batch=8,
    workers=2,
    lr0=0.001,
    project="c:/Users/Aadit/OneDrive/anti/weapon_detection_system/runs_finetune",
    name="v2_gun_knife",
    exist_ok=True,
    verbose=True
)

print("Training v2 finished successfully!")
