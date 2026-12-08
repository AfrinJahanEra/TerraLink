# TerraLink waste detection: model comparison

Mode: `full` · image size 640 · run time 10.06 h

## Detectors (merged test split)

| Model | Params (M) | GFLOPs | mAP50 | mAP50-95 | Waste mAP50 | TACO | RiverRevive | RFT | CPU ONNX ms | Size MB |
|---|---|---|---|---|---|---|---|---|---|---|
| yolo26n | 2.5 | 6.0 | 0.699 | 0.480 | 0.689 | 0.605 | 0.827 | 0.834 | 36.4 | 9.9 |
| yolo11n | 2.6 | 6.6 | 0.671 | 0.464 | 0.662 | 0.576 | 0.815 | 0.811 | 56.0 | 10.7 |
| yolo11s | 9.4 | 21.7 | 0.705 | 0.490 | 0.709 | 0.637 | 0.822 | 0.811 | 131.8 | 37.9 |
| rfdetr_nano | – | – | 0.699 | 0.492 | 0.696 | – | – | – | 182.2 | 113.1 |

## Does this photo show waste? (image level, test split)

Thresholds are chosen on the val split and applied unchanged to test. External recall is on web photos of polluted waterways that no model trained on. Clean-scene false alarms are on Intel scene photos.

| Method | AUROC | AP | Precision | Recall | F1 | External recall | Clean false alarms | CPU ms |
|---|---|---|---|---|---|---|---|---|
| Hybrid: rfdetr_nano + CLIP | 0.991 | 0.990 | 0.963 | 0.968 | 0.965 | 0.983 | 0.010 | 293.9 |
| rfdetr_nano detector | 0.991 | 0.990 | 0.942 | 0.979 | 0.960 | 0.966 | 0.015 | 182.2 |
| Hybrid: yolo26n + CLIP | 0.986 | 0.982 | 0.900 | 0.979 | 0.938 | 0.931 | 0.045 | 148.1 |
| yolo11s detector | 0.971 | 0.962 | 0.905 | 0.966 | 0.935 | 0.862 | 0.052 | 131.8 |
| Hybrid: yolo11s + CLIP | 0.985 | 0.983 | 0.882 | 0.983 | 0.930 | 0.966 | 0.068 | 243.6 |
| Hybrid: yolo11n + CLIP | 0.986 | 0.983 | 0.880 | 0.981 | 0.928 | 0.948 | 0.070 | 167.7 |
| yolo26n detector | 0.979 | 0.974 | 0.882 | 0.977 | 0.927 | 0.914 | 0.062 | 36.4 |
| yolo11n detector | 0.978 | 0.975 | 0.873 | 0.977 | 0.922 | 0.948 | 0.087 | 56.0 |
| CLIP ViT-B/32 zero-shot (current app) | 0.891 | 0.880 | 0.591 | 0.970 | 0.734 | 1.000 | 0.440 | 111.8 |
| Current app heuristic (colour/texture) | 0.435 | 0.401 | 0.465 | 0.987 | 0.632 | 1.000 | 0.968 | 30.6 |

## Dataset

```
{
 "taco/train": {
  "kept": 4200,
  "near_duplicates_dropped": 0
 },
 "taco/val": {
  "kept": 1546,
  "near_duplicates_dropped": 158
 },
 "taco/test": {
  "kept": 80,
  "near_duplicates_dropped": 20
 },
 "riverrevive/train": {
  "kept": 1693,
  "near_duplicates_dropped": 0
 },
 "riverrevive/val": {
  "kept": 188,
  "near_duplicates_dropped": 24
 },
 "riverrevive/test": {
  "kept": 186,
  "near_duplicates_dropped": 26
 },
 "rft/train": {
  "kept": 1680,
  "near_duplicates_dropped": 0
 },
 "rft/val": {
  "kept": 212,
  "near_duplicates_dropped": 27
 },
 "rft/test": {
  "kept": 429,
  "near_duplicates_dropped": 52
 },
 "image_level": {
  "val": {
   "positive": 1500,
   "negative": 560
  },
  "test": {
   "positive": 533,
   "negative": 620
  }
 },
 "images": {
  "train": 8373,
  "val": 1946,
  "test": 695
 }
}
```

## Notes

- CPU times are ONNX Runtime on Kaggle's CPU with all its threads, at batch 1; a recent laptop CPU is usually as fast or faster.
- YOLO26 and YOLO11 are Ultralytics models under AGPL-3.0; RF-DETR is Apache-2.0.
- The heuristic score is min(peak/22, clutter/0.4); the app's own rule is the same score >= 1.
