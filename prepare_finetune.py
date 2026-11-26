import os
import cv2
import numpy as np
import shutil
from pathlib import Path
from ultralytics import YOLO

base_dir = Path("c:/Users/Aadit/OneDrive/anti/weapon_detection_system/finetune_data")
if base_dir.exists():
    shutil.rmtree(base_dir)

images_train = base_dir / "images" / "train"
labels_train = base_dir / "labels" / "train"
images_val = base_dir / "images" / "val"
labels_val = base_dir / "labels" / "val"

for p in [images_train, labels_train, images_val, labels_val]:
    p.mkdir(parents=True, exist_ok=True)

# Base knife image
crop = cv2.imread("crop.jpg")
h, w, _ = crop.shape

# Knife box: [92.8, 271.0, 761.7, 507.7]
x1, y1, x2, y2 = 90, 265, 765, 510
# In YOLO format: class x_center y_center width height (normalized)
knife_cls_id = 3 # In threat_best.pt: 0: Gun, 1: explosion, 2: grenade, 3: knife

xc = ((x1 + x2) / 2.0) / w
yc = ((y1 + y2) / 2.0) / h
bw = (x2 - x1) / w
bh = (y2 - y1) / h

print(f"Base box: {xc:.4f}, {yc:.4f}, {bw:.4f}, {bh:.4f}")

# Generate augmentations
samples = []
for i in range(50):
    img = crop.copy()
    
    # Random brightness
    alpha = np.random.uniform(0.7, 1.3) # contrast
    beta = np.random.randint(-30, 30)   # brightness
    img = cv2.convertScaleAbs(img, alpha=alpha, beta=beta)
    
    # Random blur
    if np.random.rand() > 0.5:
        k = np.random.choice([3, 5])
        img = cv2.GaussianBlur(img, (k, k), 0)
        
    cur_xc, cur_yc, cur_bw, cur_bh = xc, yc, bw, bh
    
    # Random horizontal flip
    if np.random.rand() > 0.5:
        img = cv2.flip(img, 1)
        cur_xc = 1.0 - cur_xc
        
    samples.append((img, (cur_xc, cur_yc, cur_bw, cur_bh)))

# Save train / val
for idx, (img, box) in enumerate(samples):
    is_val = (idx % 5 == 0)
    target_img_dir = images_val if is_val else images_train
    target_lbl_dir = labels_val if is_val else labels_train
    
    fname = f"knife_aug_{idx:03d}"
    cv2.imwrite(str(target_img_dir / f"{fname}.jpg"), img)
    with open(target_lbl_dir / f"{fname}.txt", "w") as f:
        f.write(f"{knife_cls_id} {box[0]:.6f} {box[1]:.6f} {box[2]:.6f} {box[3]:.6f}\n")

# Add some negative background samples (no weapons)
# e.g., upper half of the crop (user's face, wall)
neg_img = crop[:int(h*0.45), :]
for idx in range(10):
    is_val = (idx % 4 == 0)
    target_img_dir = images_val if is_val else images_train
    target_lbl_dir = labels_val if is_val else labels_train
    
    fname = f"neg_sample_{idx:02d}"
    alpha = np.random.uniform(0.8, 1.2)
    sample_neg = cv2.convertScaleAbs(neg_img, alpha=alpha, beta=np.random.randint(-20, 20))
    cv2.imwrite(str(target_img_dir / f"{fname}.jpg"), sample_neg)
    with open(target_lbl_dir / f"{fname}.txt", "w") as f:
        pass # Empty annotation = no objects

# Write data.yaml
yaml_content = f"""
path: {base_dir.as_posix()}
train: images/train
val: images/val

names:
  0: Gun
  1: explosion
  2: grenade
  3: knife
"""

yaml_path = base_dir / "data.yaml"
yaml_path.write_text(yaml_content.strip())
print("Dataset created at", base_dir)
