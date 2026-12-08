# TerraLink waste detection: research and training pipeline

This folder replaces the prototype detector in `app/src/services/wasteDetection.js` (a colour and texture
heuristic whose verdict a file name can change) with trained models, and measures them against what the app
uses today. Everything trains and tests on Kaggle in one run; the models it produces run on a mid-range laptop CPU.

## What the app needs

Residents send phone photos of a lake bank or the water surface. The app has to answer two questions:

1. **Is there waste in this photo?** (image level: decides whether a report is flagged, and whether a
   cleanup after-photo is clean)
2. **Where is it, and what kind?** (boxes: drawn on the photo in the report and the PDF)

The model has to run on the reviewer's laptop or in the browser, with no GPU, in well under a second.

## Datasets

Picked for ground-level and water-surface photos, open licences, and availability on Kaggle (so the
notebook reads them directly, without downloads).

| Dataset | Kaggle source | What it adds | Licence | Use |
|---|---|---|---|---|
| TACO (Trash Annotations in Context), Roboflow YOLO export | `vencerlanz09/taco-dataset-yolo-format` | Litter on the ground in real scenes, 18 classes | CC BY 4.0 | train, val, test |
| RiverRevive | `kdas2004/riverrevive-floating-river-waste-detection` | Floating waste in rivers: cans, bags, bottles, containers, plus dead fish and water hyacinth. Split by original photo, so no leakage | CC BY 4.0 | train, val, test (originals only; the 7 pre-made augmented copies per photo are skipped) |
| River Floating Trash (RFT) | `zhiaun/river-floating-trash-datasets` | 2,400 water-surface photos, including leaves, branches and grass that are **not** waste | Apache-2.0 | train, val, test |
| Intel Image Classification | `puneet6060/intel-image-classification` | Clean scenes (sea, street, forest, buildings) | Kaggle listing | background images in training; clean negatives for image-level testing |
| Water Trash Image Dataset | `suhailsh7/water-trash-dataset` | 58 web photos of polluted waterways, including Dhaka's Turag river | not stated | **test only**, as an outside check; never trained on |

Looked at and left out:

- **UAVVaste** and the **Saigon River UAV** set: drone views from 10 m and higher, not how a resident takes a photo.
- **Narmada river plastic**: 12 MB drone frames, same mismatch.
- **IWHR floating debris** (Pascal VOC): no licence stated.
- **FloW** (floating waste from a boat): access only by application.
- **DetectWaste**: a careful merge of TACO and others, but not hosted on Kaggle; worth adding later.

### One label set

Sources label differently ("Plastic bag - wrapper", "bag", "plastic-bag"), so every label is mapped to five
TerraLink classes: `plastic`, `metal_glass`, `paper`, `other_waste` and `natural`. `natural` (leaves, branches,
grass, water hyacinth, dead fish) is kept as a class so the model learns that floating vegetation is not litter.
The full mapping is `CLASS_MAP` in the pipeline.

### Leakage checks

- RiverRevive's augmented copies are dropped; Ultralytics augments on the fly instead.
- Any val or test photo whose perceptual hash matches a training photo is dropped (TACO's Roboflow export has
  several exports of the same source photo).
- The water-trash photos and the Intel test scenes are never used for training.

## Methods compared

| Method | What it is | Why it is in the comparison |
|---|---|---|
| Current heuristic | Python port of the app's colour and texture grid, without the file-name shortcut | The baseline to beat |
| CLIP ViT-B/32 zero-shot | The app's after-photo check, with the same eight descriptions | Answers "is there waste?" with no training; about 89 MB |
| **YOLO26n** | Ultralytics, 2025. Drops NMS and DFL, which mostly helps on CPUs | Ultralytics reports up to 43% faster CPU ONNX inference than YOLO11n. An independent Raspberry Pi 5 test found about 12% |
| YOLO11n | Ultralytics nano, about 2.6 M parameters | The common lightweight reference |
| YOLO11s | Ultralytics small, about 9.4 M parameters | Shows what a 3–4× bigger model buys in accuracy |
| RF-DETR Nano | Roboflow transformer detector, real-time | **Apache-2.0**. YOLO26 and YOLO11 are AGPL-3.0, which matters if TerraLink is ever closed-source or sold |
| **Hybrid** | Logistic fusion of the detector's strongest box, its box count and CLIP's waste probability, fitted on val | Detectors miss waste that is scattered or tiny; CLIP sees the whole scene. Together they should flag photos more reliably than either alone |

The hybrid keeps the detector's boxes for drawing, and uses the fused score only for the yes/no decision.

### Why small models

Recent work on litter keeps finding two things. Tiny objects (cigarettes, bottle caps) are hard for every
real-time model. TACO on its own gives low scores, around mAP50 0.29 for YOLO11s-seg, because it is small and
unbalanced. Merging datasets and coarsening the classes is the usual answer, and the class-level numbers
matter less to TerraLink than "is there waste and roughly where".

## How the pipeline runs

`terralink_waste_pipeline.py` is one Kaggle script notebook (T4 GPU, internet on). Each stage saves its results
before the next starts:

1. Build the merged dataset (symlinks into `/tmp`, so nothing large is copied).
2. Score the image-level set with the heuristic and CLIP.
3. Train YOLO26n, YOLO11n and YOLO11s, each on a time budget (`time=` in Ultralytics, which also fits the
   learning-rate schedule to that time). Test each one straight away: mAP on the merged test set and per source,
   image-level scores, a few annotated photos, ONNX export and a CPU timing.
4. Train RF-DETR Nano in a separate process with a hard timeout, then evaluate it with COCO metrics.
5. Fit the hybrids and write `results/report.md` and `results/results.json`.

### Fitting in Kaggle's limits

- **12-hour limit:** the whole run is capped at 11 h. Each model's time shrinks if an earlier stage ran long,
  and 0.9 h is held back for testing and the report.
- **Memory:** fixed batch sizes (32 for nano, 24 for small, 8 with 2 accumulation steps for RF-DETR), no image
  caching in RAM, 4 loader workers, images streamed during prediction, and GPU memory freed between models.
  RF-DETR runs in its own process, so its memory is returned when it ends.
- **Checkpoints:** Ultralytics writes `last.pt` and `best.pt` every epoch and a snapshot every 10 epochs;
  RF-DETR writes `last.ckpt` and its best weights every epoch. A finished model writes `done.json`.
- **Resuming:** `./push.sh full --resume` attaches the previous run's output. Finished models are skipped,
  unfinished ones continue from their last checkpoint.

## Running it

```bash
export KAGGLE_USERNAME=... KAGGLE_KEY=...   # or source them from the repo .env
./push.sh smoke      # every stage on a tiny slice, a few minutes
./push.sh full       # the real run, about 11 hours on a T4
kaggle kernels output <user>/terralink-waste-detection -p output/
```

Outputs: `results/report.md`, `results/results.json`, `export/<model>/model.onnx` and `best.pt`,
`runs/<model>/` (Ultralytics logs, curves and checkpoints), `samples/<model>/` (annotated test photos)
and `pipeline.log`.

## Results of the full run (2026-12-08, 10.06 h on Kaggle)

Full tables: [results/report.md](results/report.md). Weights, ONNX files and checkpoints are in the output of the
Kaggle notebook `terralink-waste-detection`.

| Method | Box mAP50 | Photo-level F1 | Clean-scene false alarms | CPU ms |
|---|---|---|---|---|
| RF-DETR Nano + CLIP | 0.699 | 0.965 | 1.0% | 294 |
| RF-DETR Nano | 0.699 | 0.960 | 1.5% | 182 |
| YOLO26n + CLIP | 0.699 | 0.938 | 4.5% | 148 |
| YOLO26n | 0.699 | 0.927 | 6.2% | 36 |
| CLIP (app today) | none | 0.734 | 44.0% | 112 |
| Heuristic (app today) | none | 0.632 | 96.8% | 31 |

**Choice:** YOLO26n for laptops (about 10 MB, 36 ms). If AGPL-3.0 is not acceptable, RF-DETR Nano
(Apache-2.0, 113 MB, 182 ms). CLIP adds little to either trained detector.

**Read these numbers with care:**

- The TACO test split is only 80 photos, and the TACO export holds several copies of each source photo. The
  perceptual-hash filter drops near-identical ones only, so flipped or cropped copies may cross splits.
- Clean negatives in the photo-level test are mostly Intel scene photos, which look unlike the waste photos.
  False alarms on real clean Dhaka lake photos are probably higher.
- RF-DETR was stopped by its 1.9 h budget; `./push.sh full --resume` continues it.
- CPU times are native ONNX Runtime. In a browser (onnxruntime-web) expect slower; this is not measured.

## Sources

- [TACO: Trash Annotations in Context (paper)](https://arxiv.org/pdf/2003.06975)
- [Waste datasets review](https://github.com/AgaMiko/waste-datasets-review)
- [YOLO26 documentation](https://docs.ultralytics.com/models/yolo26/) and [YOLO26 paper](https://arxiv.org/html/2509.25164v3)
- [YOLO26 on edge devices, independent benchmark](https://arxiv.org/pdf/2607.09835)
- [YOLO11 fine-tuned on TACO, model card](https://huggingface.co/CatSat/yolov11-litter-materials)
- [RoLID-11K: small roadside litter detection](https://arxiv.org/html/2601.00398)
- [YOLO-Float: floating waste detection](https://www.mdpi.com/2077-1312/11/12/2234)
- [Plastic in river (Hugging Face)](https://huggingface.co/datasets/Kili/plastic_in_river/blob/main/dataset_infos.json) and [Riverine Plastic Litter Dataset](https://data.mendeley.com/datasets/7yvrhkxz22/1), candidates not on Kaggle
