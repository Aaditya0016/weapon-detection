import os
import cv2
import numpy as np
import shutil
from pathlib import Path
from ultralytics import YOLO

base_dir = Path("c:/Users/Aadit/OneDrive/anti/weapon_detection_system/finetune_data_v2")
if base_dir.exists():
    try:
        shutil.rmtree(base_dir)
    except Exception:
        pass

images_train = base_dir / "images" / "train"
labels_train = base_dir / "labels" / "train"
images_val = base_dir / "images" / "val"
labels_val = base_dir / "labels" / "val"

for p in [images_train, labels_train, images_val, labels_val]:
    p.mkdir(parents=True, exist_ok=True)

# Teacher model for guns
m_gun = YOLO("c:/Users/Aadit/OneDrive/anti/firearm_subh.pt")

gun_samples = []

# 1. Process whatsapp_gun.jpg
wa_path = Path("c:/Users/Aadit/OneDrive/anti/whatsapp_gun.jpg")
if wa_path.exists():
    img_wa = cv2.imread(str(wa_path))
    res_wa = m_gun.predict(img_wa, conf=0.5, verbose=False)
    h, w = img_wa.shape[:2]
    wa_boxes = []
    for r in res_wa:
        for b in r.boxes:
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            xc = ((x1 + x2) / 2.0) / w
            yc = ((y1 + y2) / 2.0) / h
            bw = (x2 - x1) / w
            bh = (y2 - y1) / h
            wa_boxes.append((xc, yc, bw, bh))
    if wa_boxes:
        gun_samples.append((img_wa, wa_boxes))

# 2. Process tiles from train_batch0, 1, 2
for batch_name in ["train_batch0.jpg", "train_batch1.jpg", "train_batch2.jpg"]:
    p = Path(f"c:/Users/Aadit/OneDrive/anti/{batch_name}")
    if not p.exists():
        continue
    mosaic = cv2.imread(str(p))
    if mosaic is None:
        continue
    # 4x4 grid of 480x480 tiles
    for gy in range(4):
        for gx in range(4):
            tile = mosaic[gy*480:(gy+1)*480, gx*480:(gx+1)*480]
            res_tile = m_gun.predict(tile, conf=0.55, verbose=False)
            boxes = []
            th, tw = tile.shape[:2]
            for r in res_tile:
                for b in r.boxes:
                    x1, y1, x2, y2 = b.xyxy[0].tolist()
                    if (x2 - x1) > 25 and (y2 - y1) > 25:
                        xc = ((x1 + x2) / 2.0) / tw
                        yc = ((y1 + y2) / 2.0) / th
                        bw = (x2 - x1) / tw
                        bh = (y2 - y1) / th
                        boxes.append((xc, yc, bw, bh))
            if boxes:
                gun_samples.append((tile, boxes))

print(f"Extracted {len(gun_samples)} real gun base scenes.")

# Generate augmentations for guns
# Class ID in data.yaml: 0 is 'Gun', 3 is 'knife'
GUN_CLS = 0
KNIFE_CLS = 3

total_gun_img = 0
for s_idx, (base_img, boxes) in enumerate(gun_samples):
    # Base sample
    h, w = base_img.shape[:2]
    for rep in range(2): # 2 augmentations per gun scene
        img = base_img.copy()
        alpha = np.random.uniform(0.75, 1.25)
        beta = np.random.randint(-25, 25)
        img = cv2.convertScaleAbs(img, alpha=alpha, beta=beta)
        
        cur_boxes = list(boxes)
        # Random horizontal flip
        if np.random.rand() > 0.5:
            img = cv2.flip(img, 1)
            cur_boxes = [(1.0 - xc, yc, bw, bh) for (xc, yc, bw, bh) in cur_boxes]
            
        is_val = (total_gun_img % 6 == 0)
        target_img_dir = images_val if is_val else images_train
        target_lbl_dir = labels_val if is_val else labels_train
        
        fname = f"gun_{total_gun_img:04d}"
        cv2.imwrite(str(target_img_dir / f"{fname}.jpg"), img)
        with open(target_lbl_dir / f"{fname}.txt", "w") as f:
            for b in cur_boxes:
                f.write(f"{GUN_CLS} {b[0]:.6f} {b[1]:.6f} {b[2]:.6f} {b[3]:.6f}\n")
        total_gun_img += 1

print(f"Saved {total_gun_img} gun training/val images.")

# 3. Add Knife Samples (from user's camera feed)
crop_path = Path("c:/Users/Aadit/OneDrive/anti/crop.jpg")
crop = cv2.imread(str(crop_path))
if crop is not None:
    ch, cw, _ = crop.shape
    x1, y1, x2, y2 = 90, 265, 765, 510
    k_xc = ((x1 + x2) / 2.0) / cw
    k_yc = ((y1 + y2) / 2.0) / ch
    k_bw = (x2 - x1) / cw
    k_bh = (y2 - y1) / ch
    
    total_knife_img = 0
    for idx in range(60):
        img = crop.copy()
        alpha = np.random.uniform(0.7, 1.3)
        beta = np.random.randint(-30, 30)
        img = cv2.convertScaleAbs(img, alpha=alpha, beta=beta)
        if np.random.rand() > 0.5:
            k = np.random.choice([3, 5])
            img = cv2.GaussianBlur(img, (k, k), 0)
        cur_k_xc = k_xc
        if np.random.rand() > 0.5:
            img = cv2.flip(img, 1)
            cur_k_xc = 1.0 - cur_k_xc
            
        is_val = (idx % 6 == 0)
        target_img_dir = images_val if is_val else images_train
        target_lbl_dir = labels_val if is_val else labels_train
        
        fname = f"knife_{idx:03d}"
        cv2.imwrite(str(target_img_dir / f"{fname}.jpg"), img)
        with open(target_lbl_dir / f"{fname}.txt", "w") as f:
            f.write(f"{KNIFE_CLS} {cur_k_xc:.6f} {k_yc:.6f} {k_bw:.6f} {k_bh:.6f}\n")
        total_knife_img += 1
    print(f"Saved {total_knife_img} knife training/val images.")

    # 4. Add Negative Background Samples (no weapon)
    neg_img = crop[:int(ch*0.45), :]
    for idx in range(20):
        is_val = (idx % 5 == 0)
        target_img_dir = images_val if is_val else images_train
        target_lbl_dir = labels_val if is_val else labels_train
        
        fname = f"neg_{idx:02d}"
        alpha = np.random.uniform(0.8, 1.2)
        sample_neg = cv2.convertScaleAbs(neg_img, alpha=alpha, beta=np.random.randint(-20, 20))
        cv2.imwrite(str(target_img_dir / f"{fname}.jpg"), sample_neg)
        with open(target_lbl_dir / f"{fname}.txt", "w") as f:
            pass # Empty annotation = no weapons
    print("Saved 20 negative background samples.")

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
print(f"Dataset generated at {base_dir} with data.yaml successfully!")
