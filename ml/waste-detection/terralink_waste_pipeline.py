"""
TerraLink waste detection: train, test and compare models on Kaggle in one run.

What it does, in order (each stage writes its results before the next starts):
  1. Builds one merged YOLO dataset from three openly licensed sources (TACO, RiverRevive, River Floating Trash),
     maps their labels to five TerraLink classes, adds clean background scenes, and drops val/test images that
     are near-duplicates of training images.
  2. Scores the image-level evaluation set with the two methods the app uses today: the colour/texture heuristic
     (a port of app/src/services/wasteDetection.js) and CLIP ViT-B/32 zero-shot (app/src/services/cleanupAi.js).
  3. Trains YOLO26n, YOLO11n and YOLO11s, each on a time budget, and tests each one right after it finishes.
  4. Trains RF-DETR Nano (Apache-2.0) in a separate process, so a crash or the time limit cannot take the run down.
  5. Exports every detector to ONNX and times it on the CPU, as a stand-in for a mid-range laptop.
  6. Fits the hybrid (detector + CLIP, logistic fusion on the val split) and writes report.md and results.json.

Checkpoints: Ultralytics saves last.pt and best.pt every epoch and a snapshot every 10 epochs; RF-DETR saves
last.ckpt every epoch. A finished model writes done.json. If a later run attaches this notebook's earlier
output as an input, finished models are skipped and unfinished ones resume from last.pt / last.ckpt.

MODE is set by push.sh: "smoke" runs every stage on a tiny slice in a few minutes; "full" is the real run.
"""
import gc
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

MODE = "full"

START = time.time()
INPUT = Path("/kaggle/input")
WORK = Path("/kaggle/working")
DATA = Path("/tmp/tl_data")
COCO = Path("/tmp/tl_coco")
RUNS = WORK / "runs"
RESULTS = WORK / "results"
EXPORT = WORK / "export"
LOG_FILE = WORK / "pipeline.log"

CONFIG = {
    "full": {
        "imgsz": 640,
        # Hard wall for the whole run, kept under Kaggle's 12 h limit. Evaluation time is reserved out of it.
        "budget_h": 11.0,
        "reserve_h": 0.9,
        "yolo": [("yolo26n", "yolo26n.pt", 2.6, 32), ("yolo11n", "yolo11n.pt", 2.2, 32), ("yolo11s", "yolo11s.pt", 2.8, 24)],
        "rfdetr": {"hours": 1.9, "epochs": 25, "batch": 8, "accum": 2},
        "epochs": 200,
        "patience": 40,
        "fraction": 1.0,
        "background": 800,
        "img_eval_cap": 1500,
        "img_eval_neg": 400,
        "bench_iters": 50,
        "subset": None,
    },
    "smoke": {
        "imgsz": 320,
        "budget_h": 1.2,
        "reserve_h": 0.3,
        "yolo": [("yolo26n", "yolo26n.pt", 0.04, 16), ("yolo11n", "yolo11n.pt", 0.03, 16)],
        "rfdetr": {"hours": 0.12, "epochs": 1, "batch": 4, "accum": 1},
        "epochs": 1,
        "patience": 5,
        "fraction": 1.0,
        "background": 30,
        "img_eval_cap": 60,
        "img_eval_neg": 30,
        "bench_iters": 5,
        # Keep only this many images per source and split, so every stage runs end to end in minutes.
        "subset": 120,
    },
}[MODE]

CLASSES = ["plastic", "metal_glass", "paper", "other_waste", "natural"]
WASTE_IDS = {0, 1, 2, 3}
# Source label -> TerraLink class. Natural floating matter is kept as its own class so the model learns
# that leaves, branches and water hyacinth are not litter.
CLASS_MAP = {
    # TACO (Roboflow export, 18 classes)
    "aluminium foil": 1, "bottle cap": 0, "bottle": 0, "broken glass": 1, "can": 1, "carton": 2, "cigarette": 3,
    "cup": 0, "lid": 0, "other litter": 3, "other plastic": 0, "paper": 2, "plastic bag - wrapper": 0,
    "plastic container": 0, "pop tab": 1, "straw": 0, "styrofoam piece": 0, "unlabeled litter": 3,
    # RiverRevive
    "bag": 0, "container": 0, "dead-fish": 4, "water-hyacinth": 4,
    # River Floating Trash
    "grass": 4, "branch": 4, "milk-box": 2, "plastic-bag": 0, "plastic-garbage": 0, "ball": 0, "leaf": 4,
}
# The same descriptions the app's CLIP check uses (app/src/data/clipLabels.json).
CLIP_LABELS = [
    ("waste", "a photo of a pile of garbage and plastic waste dumped on the ground"),
    ("waste", "a photo of litter and rubbish scattered everywhere"),
    ("waste", "a photo of a dirty polluted riverbank full of trash"),
    ("waste", "a photo of plastic bottles and bags floating in dirty water"),
    ("clean", "a photo of a clean lake shore with no litter"),
    ("clean", "a photo of calm clear water in a lake"),
    ("clean", "a photo of green grass and trees in a clean park"),
    ("clean", "a photo of a clean swept street with no trash"),
]
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
SPLIT_ALIASES = {"train": "train", "valid": "val", "val": "val", "test": "test"}
BACKGROUND_SCENES = ["sea", "street", "forest", "buildings"]

for folder in (RUNS, RESULTS, EXPORT):
    folder.mkdir(parents=True, exist_ok=True)


def log(*parts):
    line = f"[{(time.time() - START) / 3600:5.2f}h] " + " ".join(str(part) for part in parts)
    print(line, flush=True)
    with LOG_FILE.open("a") as handle:
        handle.write(line + "\n")


def hours_left():
    return CONFIG["budget_h"] - (time.time() - START) / 3600


def save_results(results):
    (RESULTS / "results.json").write_text(json.dumps(results, indent=2, default=float))


def sh(command, check=True):
    log("$", command)
    return subprocess.run(command, shell=True, check=check)


def free_memory():
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


# --------------------------------------------------------------------------------------------------------------
# 0. Environment
# --------------------------------------------------------------------------------------------------------------

def install():
    sh("pip install -q -U ultralytics onnx onnxslim onnxruntime 2>&1 | tail -n 2", check=False)
    sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", check=False)
    sh("free -g | head -2; nproc; df -h /kaggle/working /tmp | tail -2", check=False)


# --------------------------------------------------------------------------------------------------------------
# 1. Dataset
# --------------------------------------------------------------------------------------------------------------

def find_sources():
    """Locates each dataset under /kaggle/input by a file it is known to contain, whatever the mount path."""
    import yaml

    found = {}
    for path in INPUT.rglob("*.yaml"):
        try:
            names = yaml.safe_load(path.read_text()).get("names")
        except Exception:
            continue
        names = list(names.values()) if isinstance(names, dict) else names
        lowered = [str(name).lower() for name in names or []]
        if "aluminium foil" in lowered:
            found["taco"] = (path.parent, names)
        elif "water-hyacinth" in lowered:
            found["riverrevive"] = (path.parent, names)
        elif "milk-box" in lowered:
            found["rft"] = (path.parent, names)
    for path in INPUT.rglob("Water Trash Dataset"):
        if path.is_dir():
            found["watertrash"] = (path, None)
            break
    for path in INPUT.rglob("seg_train"):
        if path.is_dir() and (path / "seg_train").is_dir():
            found["intel"] = (path.parent, None)
            break
    for key, (root, _) in found.items():
        log(f"source {key}: {root}")
    missing = {"taco", "riverrevive", "rft", "intel"} - set(found)
    if missing:
        raise SystemExit(f"Missing datasets: {sorted(missing)}. Check dataset_sources in kernel-metadata.json.")
    return found


def split_of(path):
    for part in reversed(path.parts):
        if part.lower() in SPLIT_ALIASES:
            return SPLIT_ALIASES[part.lower()]
    return None


def label_for(image, root, label_index):
    parts = list(image.parts)
    for index in range(len(parts) - 1, -1, -1):
        if parts[index] == "images":
            candidate = Path(*parts[:index], "labels", *parts[index + 1:]).with_suffix(".txt")
            if candidate.exists():
                return candidate
    return label_index.get(image.stem)


def read_yolo(label_path, names, source):
    """YOLO boxes (or polygons, turned into boxes) remapped to TerraLink classes."""
    boxes = []
    for line in label_path.read_text().splitlines():
        values = line.split()
        if len(values) < 5:
            continue
        cls = int(float(values[0]))
        if names is None:
            mapped = 3  # unknown taxonomy: counts as waste, only used for image-level checks
        else:
            name = str(names[cls]).lower() if cls < len(names) else ""
            mapped = CLASS_MAP.get(name)
            if mapped is None:
                log(f"  {source}: unmapped label '{name}', counted as other_waste")
                CLASS_MAP[name] = mapped = 3
        coords = [float(value) for value in values[1:]]
        if len(coords) == 4:
            cx, cy, w, h = coords
        else:
            xs, ys = coords[0::2], coords[1::2]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        x0, y0 = max(0.0, cx - w / 2), max(0.0, cy - h / 2)
        x1, y1 = min(1.0, cx + w / 2), min(1.0, cy + h / 2)
        if x1 - x0 > 1e-4 and y1 - y0 > 1e-4:
            boxes.append((mapped, (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0))
    return boxes


def collect(source, root, names):
    """Every labelled image of a source as (split, image path, boxes)."""
    label_index = {path.stem: path for path in root.rglob("*.txt") if path.name != "classes.txt"}
    records, skipped = [], 0
    for image in sorted(root.rglob("*")):
        if image.suffix.lower() not in IMAGE_EXT or "images" not in image.parts:
            continue
        # RiverRevive ships 7 augmented copies of every photo; online augmentation replaces them.
        if source == "riverrevive" and image.name.startswith("aug_"):
            continue
        split = split_of(image)
        label = label_for(image, root, label_index)
        if split is None or label is None:
            skipped += 1
            continue
        records.append((split, image, read_yolo(label, names, source)))
    log(f"  {source}: {len(records)} images ({skipped} without split or label skipped)")
    return records


def ahash(path):
    from PIL import Image

    with Image.open(path) as image:
        pixels = list(image.convert("L").resize((8, 8)).getdata())
    mean = sum(pixels) / 64
    return sum(1 << index for index, value in enumerate(pixels) if value > mean)


def link(src, dst):
    if not dst.exists():
        os.symlink(src, dst)


def build_dataset():
    random.seed(0)
    sources = find_sources()
    if DATA.exists():
        shutil.rmtree(DATA)
    for split in ("train", "val", "test"):
        (DATA / "images" / split).mkdir(parents=True)
        (DATA / "labels" / split).mkdir(parents=True)

    records = {}
    for source in ("taco", "riverrevive", "rft"):
        root, names = sources[source]
        rows = collect(source, root, names)
        by_split = {}
        for row in rows:
            by_split.setdefault(row[0], []).append(row)
        # A source without a test split gives half of its val split to test.
        if "test" not in by_split and "val" in by_split:
            val = by_split["val"]
            random.shuffle(val)
            by_split["test"] = [("test", image, boxes) for _, image, boxes in val[: len(val) // 2]]
            by_split["val"] = val[len(val) // 2:]
        if CONFIG["subset"]:
            by_split = {split: random.sample(items, min(len(items), CONFIG["subset"])) for split, items in by_split.items()}
        records[source] = by_split

    train_hashes = set()
    for by_split in records.values():
        for _, image, _ in by_split.get("train", []):
            train_hashes.add(ahash(image))

    stats, item_lists = {}, {"val": [], "test": []}
    for source, by_split in records.items():
        for split in ("train", "val", "test"):
            kept = dropped = 0
            for _, image, boxes in by_split.get(split, []):
                if split != "train" and ahash(image) in train_hashes:
                    dropped += 1
                    continue
                name = f"{source}__{hashlib.md5(str(image).encode()).hexdigest()[:10]}{image.suffix.lower()}"
                link(image, DATA / "images" / split / name)
                (DATA / "labels" / split / Path(name).with_suffix(".txt")).write_text(
                    "".join(f"{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for c, x, y, w, h in boxes))
                kept += 1
                if split != "train":
                    item_lists[split].append({"path": str(DATA / "images" / split / name), "source": source,
                                              "label": int(any(c in WASTE_IDS for c, *_ in boxes))})
            stats[f"{source}/{split}"] = {"kept": kept, "near_duplicates_dropped": dropped}

    # Clean scenes as background images: train from Intel seg_train, image-level negatives from seg_test.
    intel = sources["intel"][0]
    for scene in BACKGROUND_SCENES:
        train_pool = sorted((intel / "seg_train" / "seg_train" / scene).glob("*.jpg"))
        test_pool = sorted((intel / "seg_test" / "seg_test" / scene).glob("*.jpg"))
        for image in random.sample(train_pool, min(len(train_pool), CONFIG["background"] // len(BACKGROUND_SCENES))):
            name = f"intel__{scene}_{image.name}"
            link(image, DATA / "images" / "train" / name)
            (DATA / "labels" / "train" / Path(name).with_suffix(".txt")).write_text("")
        sample = random.sample(test_pool, min(len(test_pool), 2 * CONFIG["img_eval_neg"] // len(BACKGROUND_SCENES)))
        half = len(sample) // 2
        for split, images in (("val", sample[:half]), ("test", sample[half:])):
            item_lists[split] += [{"path": str(image), "source": "intel_clean", "label": 0} for image in images]

    # External check: web photos of polluted waterways (includes Dhaka's Turag river). Never trained on.
    if "watertrash" in sources:
        for image in sorted(sources["watertrash"][0].rglob("*")):
            if image.suffix.lower() in IMAGE_EXT:
                item_lists["test"].append({"path": str(image), "source": "watertrash_external", "label": 1})

    import yaml

    (DATA / "data.yaml").write_text(yaml.safe_dump({
        "path": str(DATA), "train": "images/train", "val": "images/val", "test": "images/test",
        "names": dict(enumerate(CLASSES)),
    }))
    # One test list per source, so the report can show how each kind of photo fares.
    for source in records:
        files = sorted(str(path) for path in (DATA / "images" / "test").glob(f"{source}__*"))
        (DATA / f"test_{source}.txt").write_text("\n".join(files) + "\n")
        (DATA / f"data_{source}.yaml").write_text(yaml.safe_dump({
            "path": str(DATA), "train": "images/train", "val": "images/val", "test": f"test_{source}.txt",
            "names": dict(enumerate(CLASSES)),
        }))

    # Image-level evaluation set, capped so scoring stays quick.
    for split in item_lists:
        is_positive = [item["label"] == 1 and item["source"] != "watertrash_external" for item in item_lists[split]]
        positives = [item for item, flag in zip(item_lists[split], is_positive) if flag]
        others = [item for item, flag in zip(item_lists[split], is_positive) if not flag]
        if len(positives) > CONFIG["img_eval_cap"]:
            positives = random.sample(positives, CONFIG["img_eval_cap"])
        item_lists[split] = positives + others
    counts = {split: {"positive": sum(i["label"] for i in items), "negative": sum(1 - i["label"] for i in items)}
              for split, items in item_lists.items()}
    stats["image_level"] = counts
    stats["images"] = {split: len(list((DATA / "images" / split).iterdir())) for split in ("train", "val", "test")}
    log("dataset", json.dumps(stats))
    (RESULTS / "image_items.json").write_text(json.dumps(item_lists))
    return stats, item_lists


def build_coco():
    """The same merged dataset in COCO format, which RF-DETR reads."""
    from PIL import Image

    if COCO.exists():
        shutil.rmtree(COCO)
    for split, folder in (("train", "train"), ("val", "valid"), ("test", "test")):
        out = COCO / folder
        out.mkdir(parents=True)
        images, annotations = [], []
        for index, image in enumerate(sorted((DATA / "images" / split).iterdir())):
            with Image.open(image) as handle:
                width, height = handle.size
            link(os.path.realpath(image), out / image.name)
            images.append({"id": index, "file_name": image.name, "width": width, "height": height})
            for line in (DATA / "labels" / split / image.with_suffix(".txt").name).read_text().splitlines():
                c, x, y, w, h = line.split()
                bw, bh = float(w) * width, float(h) * height
                annotations.append({"id": len(annotations), "image_id": index, "category_id": int(c),
                                    "bbox": [float(x) * width - bw / 2, float(y) * height - bh / 2, bw, bh],
                                    "area": bw * bh, "iscrowd": 0})
        (out / "_annotations.coco.json").write_text(json.dumps({
            "info": {"description": f"TerraLink merged waste dataset, {folder}"}, "licenses": [],
            "images": images, "annotations": annotations,
            "categories": [{"id": i, "name": name, "supercategory": "waste"} for i, name in enumerate(CLASSES)],
        }))
    log("coco dataset written")


# --------------------------------------------------------------------------------------------------------------
# 2. Image-level baselines the app uses today
# --------------------------------------------------------------------------------------------------------------

def heuristic_score(path):
    """Port of the app's colour/texture detector, without its file-name shortcut."""
    import numpy as np
    from PIL import Image

    cols, rows, width = 6, 4, 120
    with Image.open(path) as image:
        image = image.convert("RGB")
        height = max(40, round(width * image.height / image.width))
        pixels = np.asarray(image.resize((width, height), Image.BILINEAR)).astype(np.float32)
    r, g, b = pixels[..., 0], pixels[..., 1], pixels[..., 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    high, low = pixels.max(-1), pixels.min(-1)
    sat = np.where(high > 0, (high - low) / np.maximum(high, 1e-6), 0)
    bright = high / 255
    natural = ((g > r * 1.08) & (g >= b * 0.9)) | ((b > r * 1.1) & (b >= g * 0.95)) | ((bright > 0.85) & (sat < 0.12))
    edge = np.zeros_like(lum)
    edge[:-1, :-1] = np.abs(lum[:-1, :-1] - lum[:-1, 1:]) + np.abs(lum[:-1, :-1] - lum[1:, :-1])
    row_of = np.minimum(rows - 1, (np.arange(height) * rows) // height)
    col_of = np.minimum(cols - 1, (np.arange(width) * cols) // width)
    scores, clutters = [], []
    for row in range(rows):
        for col in range(cols):
            mask = (row_of[:, None] == row) & (col_of[None, :] == col)
            clutter = float((~natural[mask]).mean())
            ground = 0.55 + 0.45 * row / (rows - 1)
            scores.append(float(edge[mask].mean()) * (0.35 + clutter) * ground)
            clutters.append(clutter)
    peak = sum(sorted(scores)[-3:]) / 3
    clutter = sum(clutters) / len(clutters)
    # Continuous score for ranking metrics; >= 1 means the app's rule (peak >= 22 and clutter >= 0.4) fires.
    return min(peak / 22, clutter / 0.4)


def clip_scores(paths):
    import torch
    from PIL import Image
    from transformers import CLIPModel, CLIPProcessor

    def tensor(output):
        # Newer transformers return an output object instead of a bare tensor.
        if torch.is_tensor(output):
            return output
        for key in ("image_embeds", "text_embeds", "pooler_output"):
            if getattr(output, key, None) is not None:
                return getattr(output, key)
        raise TypeError(f"Unexpected CLIP output: {type(output)}")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32").to(device).eval()
    processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
    with torch.no_grad():
        text = processor(text=[text for _, text in CLIP_LABELS], return_tensors="pt", padding=True).to(device)
        text_features = torch.nn.functional.normalize(tensor(model.get_text_features(**text)), dim=-1)
        waste = torch.tensor([group == "waste" for group, _ in CLIP_LABELS], device=device)
        out = []
        for start in range(0, len(paths), 32):
            images = []
            for path in paths[start:start + 32]:
                with Image.open(path) as image:
                    images.append(image.convert("RGB"))
            pixels = processor(images=images, return_tensors="pt").to(device)
            features = torch.nn.functional.normalize(tensor(model.get_image_features(**pixels)), dim=-1)
            probs = (100 * features @ text_features.T).softmax(-1)
            out += probs[:, waste].sum(-1).float().cpu().tolist()
    # CPU timing for one image, the way a laptop would run it.
    model = model.float().cpu()
    torch.set_num_threads(os.cpu_count() or 4)
    with Image.open(paths[0]) as image:
        one = processor(images=[image.convert("RGB")], return_tensors="pt")
    with torch.no_grad():
        for _ in range(3):
            model.get_image_features(**one)
        began = time.perf_counter()
        for _ in range(10):
            model.get_image_features(**one)
    cpu_ms = (time.perf_counter() - began) * 100
    del model
    free_memory()
    return out, cpu_ms


def score_baselines(items):
    log("scoring heuristic and CLIP baselines")
    scores = {}
    for split, rows in items.items():
        paths = [row["path"] for row in rows]
        began = time.perf_counter()
        scores.setdefault("heuristic", {})[split] = [heuristic_score(path) for path in paths]
        heuristic_ms = (time.perf_counter() - began) * 1000 / max(1, len(paths))
        clip, clip_ms = clip_scores(paths)
        scores.setdefault("clip", {})[split] = clip
    (RESULTS / "baseline_scores.json").write_text(json.dumps(scores))
    return scores, {"heuristic": heuristic_ms, "clip": clip_ms}


# --------------------------------------------------------------------------------------------------------------
# 3. YOLO detectors
# --------------------------------------------------------------------------------------------------------------

def previous_run(name):
    """A run directory for this model from an earlier version of this notebook, attached as an input."""
    for done in INPUT.rglob(f"runs/{name}/done.json"):
        return done.parent, True
    for last in INPUT.rglob(f"runs/{name}/weights/last.pt"):
        return last.parent.parent, False
    return None, False


def train_yolo(name, weights, planned_hours, batch, later_hours):
    from ultralytics import YOLO

    run_dir = RUNS / name
    if (run_dir / "done.json").exists():
        log(f"{name}: already finished in this session")
        return run_dir
    earlier, finished = previous_run(name)
    if earlier and not run_dir.exists():
        shutil.copytree(earlier, run_dir)
        log(f"{name}: restored {'finished' if finished else 'unfinished'} run from {earlier}")
        if finished:
            return run_dir

    hours = min(planned_hours, hours_left() - CONFIG["reserve_h"] - later_hours)
    if hours < min(0.02, planned_hours):
        log(f"{name}: skipped, only {hours:.2f} h left")
        return None
    last = run_dir / "weights" / "last.pt"
    if last.exists():
        log(f"{name}: resuming from {last}")
        YOLO(str(last)).train(resume=True)
    else:
        log(f"{name}: training for up to {hours:.2f} h")
        YOLO(weights).train(
            data=str(DATA / "data.yaml"), imgsz=CONFIG["imgsz"], epochs=CONFIG["epochs"], time=hours,
            patience=CONFIG["patience"], batch=batch, workers=4, cache=False, device=0, amp=True, seed=0,
            project=str(RUNS), name=name, exist_ok=True, save_period=10, fraction=CONFIG["fraction"],
            close_mosaic=10, plots=True, verbose=False)
    (run_dir / "done.json").write_text(json.dumps({"finished_at": time.time()}))
    free_memory()
    return run_dir


def benchmark_onnx(path, imgsz, iters):
    import numpy as np
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = os.cpu_count() or 4
    session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
    feeds = {}
    for spec in session.get_inputs():
        shape = [dim if isinstance(dim, int) else (1 if index == 0 else (3 if index == 1 else imgsz))
                 for index, dim in enumerate(spec.shape)]
        dtype = np.int64 if "int64" in spec.type else np.float32
        feeds[spec.name] = (np.array([[imgsz, imgsz]], dtype=dtype) if len(shape) == 2
                            else np.random.rand(*shape).astype(dtype))
    for _ in range(5):
        session.run(None, feeds)
    times = []
    for _ in range(iters):
        began = time.perf_counter()
        session.run(None, feeds)
        times.append((time.perf_counter() - began) * 1000)
    times.sort()
    return {"median_ms": times[len(times) // 2], "p90_ms": times[int(len(times) * 0.9) - 1 if len(times) > 1 else 0],
            "size_mb": path.stat().st_size / 1e6, "threads": options.intra_op_num_threads}


def box_metrics(metrics):
    box = metrics.box
    per_class = {CLASSES[int(c)]: {"ap50": float(box.ap50[i]), "ap50_95": float(box.ap[i])}
                 for i, c in enumerate(box.ap_class_index)}
    waste = [values["ap50"] for name, values in per_class.items() if name != "natural"]
    return {"map50": float(box.map50), "map50_95": float(box.map), "precision": float(box.mp), "recall": float(box.mr),
            "waste_map50": sum(waste) / len(waste) if waste else None, "per_class": per_class,
            "gpu_ms_per_image": dict(metrics.speed)}


def evaluate_yolo(name, run_dir, items):
    from ultralytics import YOLO

    weights = run_dir / "weights" / "best.pt"
    if not weights.exists():
        weights = run_dir / "weights" / "last.pt"
    model = YOLO(str(weights))
    result = {"weights": str(weights)}
    try:
        from ultralytics.utils.torch_utils import get_flops

        result["params_m"] = sum(p.numel() for p in model.model.parameters()) / 1e6
        result["gflops"] = float(get_flops(model.model, CONFIG["imgsz"]))
    except Exception as error:
        log(f"{name}: could not count parameters: {error}")
    result["test"] = box_metrics(model.val(data=str(DATA / "data.yaml"), split="test", imgsz=CONFIG["imgsz"],
                                           batch=16, plots=False, verbose=False, project=str(RUNS / "_val"), name=name))
    result["test_by_source"] = {}
    for source in ("taco", "riverrevive", "rft"):
        if (DATA / f"data_{source}.yaml").exists():
            try:
                metrics = model.val(data=str(DATA / f"data_{source}.yaml"), split="test", imgsz=CONFIG["imgsz"],
                                    batch=16, plots=False, verbose=False, project=str(RUNS / "_val"), name=f"{name}_{source}")
                result["test_by_source"][source] = {"map50": float(metrics.box.map50), "map50_95": float(metrics.box.map)}
            except Exception as error:
                log(f"{name}: per-source test on {source} failed: {error}")

    # Image-level score: the strongest waste box in the photo.
    scores = {}
    for split, rows in items.items():
        values = []
        for start in range(0, len(rows), 32):
            for prediction in model.predict([row["path"] for row in rows[start:start + 32]], imgsz=CONFIG["imgsz"],
                                            conf=0.05, verbose=False, device=0):
                confs = [float(conf) for cls, conf in zip(prediction.boxes.cls.tolist(), prediction.boxes.conf.tolist())
                         if int(cls) in WASTE_IDS]
                values.append([max(confs, default=0.0), len(confs)])
        scores[split] = values
    result["image_scores"] = scores

    # A few annotated test photos to look at.
    samples = sorted((DATA / "images" / "test").iterdir())[:: max(1, len(list((DATA / "images" / "test").iterdir())) // 12)][:12]
    model.predict([str(path) for path in samples], imgsz=CONFIG["imgsz"], conf=0.25, save=True, verbose=False,
                  project=str(WORK / "samples"), name=name, exist_ok=True)

    export_dir = EXPORT / name
    export_dir.mkdir(parents=True, exist_ok=True)
    try:
        onnx_path = Path(model.export(format="onnx", imgsz=CONFIG["imgsz"], simplify=True, device="cpu"))
        shutil.copy(onnx_path, export_dir / "model.onnx")
        shutil.copy(weights, export_dir / "best.pt")
        result["cpu_onnx"] = benchmark_onnx(export_dir / "model.onnx", CONFIG["imgsz"], CONFIG["bench_iters"])
    except Exception as error:
        log(f"{name}: ONNX export or benchmark failed: {error}")
    del model
    free_memory()
    return result


# --------------------------------------------------------------------------------------------------------------
# 4. RF-DETR, in its own process
# --------------------------------------------------------------------------------------------------------------

RFDETR_STAGE = r'''
import json, os, sys, time
from pathlib import Path
config = json.loads(Path(sys.argv[1]).read_text())
mode = sys.argv[2]
out = Path(config["output_dir"])
from rfdetr import RFDETRNano

def checkpoint():
    for name in ("checkpoint_best_total.pth", "checkpoint_best_ema.pth", "checkpoint_best_regular.pth", "checkpoint.pth"):
        if (out / name).exists():
            return out / name
    found = sorted(list(out.rglob("*.pth")) + list(out.rglob("*.ckpt")), key=lambda p: p.stat().st_mtime)
    return found[-1] if found else None

if mode == "train":
    # Newer RF-DETR (Lightning) keeps its resume point in last.ckpt; older versions used checkpoint.pth.
    resume = next((out / name for name in ("last.ckpt", "checkpoint.pth") if (out / name).exists()), out / "none")
    model = RFDETRNano()
    model.train(dataset_dir=config["dataset_dir"], epochs=config["epochs"], batch_size=config["batch"],
                grad_accum_steps=config["accum"], lr=1e-4, output_dir=str(out), early_stopping=True,
                resume=str(resume) if resume.exists() else None)
    (out / "done.json").write_text(json.dumps({"finished_at": time.time()}))
else:
    import numpy as np
    from PIL import Image
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval
    weights = checkpoint()
    if weights is None:
        Path(config["result"]).write_text(json.dumps({"error": "no RF-DETR checkpoint was saved"}))
        sys.exit(0)
    print("evaluating", weights, flush=True)
    model = RFDETRNano(pretrain_weights=str(weights), num_classes=len(config["classes"]))
    result = {"weights": str(weights)}
    gt = COCO(str(Path(config["dataset_dir"]) / "test" / "_annotations.coco.json"))
    detections, seen_classes = [], set()
    for image_id, info in gt.imgs.items():
        with Image.open(Path(config["dataset_dir"]) / "test" / info["file_name"]) as image:
            found = model.predict(image.convert("RGB"), threshold=0.01)
        for (x0, y0, x1, y1), cls, conf in zip(found.xyxy.tolist(), found.class_id.tolist(), found.confidence.tolist()):
            seen_classes.add(int(cls))
            detections.append({"image_id": image_id, "category_id": int(cls), "bbox": [x0, y0, x1 - x0, y1 - y0], "score": float(conf)})
    result["predicted_class_ids"] = sorted(seen_classes)
    if detections:
        evaluator = COCOeval(gt, gt.loadRes(detections), "bbox")
        evaluator.evaluate(); evaluator.accumulate(); evaluator.summarize()
        result["test"] = {"map50_95": float(evaluator.stats[0]), "map50": float(evaluator.stats[1])}
        per_class = {}
        for index, cat in enumerate(evaluator.params.catIds):
            precision = evaluator.eval["precision"][0, :, index, 0, 2]
            valid = precision[precision > -1]
            per_class[config["classes"][cat]] = {"ap50": float(valid.mean()) if valid.size else None}
        result["test"]["per_class"] = per_class
        waste = [v["ap50"] for k, v in per_class.items() if k != "natural" and v["ap50"] is not None]
        result["test"]["waste_map50"] = sum(waste) / len(waste) if waste else None
    items = json.loads(Path(config["items"]).read_text())
    scores = {}
    for split, rows in items.items():
        values = []
        for row in rows:
            with Image.open(row["path"]) as image:
                found = model.predict(image.convert("RGB"), threshold=0.05)
            confs = [float(c) for cls, c in zip(found.class_id.tolist(), found.confidence.tolist()) if int(cls) in config["waste_ids"]]
            values.append([max(confs, default=0.0), len(confs)])
        scores[split] = values
    result["image_scores"] = scores
    try:
        model.export(output_dir=str(out / "export"))
        result["onnx"] = [str(p) for p in (out / "export").glob("*.onnx")]
    except Exception as error:
        result["export_error"] = str(error)
    Path(config["result"]).write_text(json.dumps(result))
'''


def run_rfdetr(items):
    settings = CONFIG["rfdetr"]
    out = RUNS / "rfdetr_nano"
    out.mkdir(parents=True, exist_ok=True)
    result_path = RESULTS / "rfdetr_raw.json"
    earlier, finished = previous_run("rfdetr_nano")
    if earlier and not any(out.iterdir()):
        shutil.copytree(earlier, out, dirs_exist_ok=True)
        log(f"rfdetr_nano: restored run from {earlier}")
    # Its own virtual environment: it sees the preinstalled packages, but anything RF-DETR upgrades
    # (torch included) lands in the venv and never changes the environment Ultralytics runs in.
    venv = Path("/tmp/rfdetr_venv")
    python = venv / "bin" / "python"
    if not python.exists():
        # --without-pip: Kaggle lacks ensurepip. The system pip, run by the venv interpreter, installs into the venv.
        sh(f"{sys.executable} -m venv --without-pip --system-site-packages {venv}")
    result = subprocess.run(f"{python} -m pip install -q 'rfdetr[train,loggers]' pycocotools 2>&1 | tail -n 3",
                            shell=True, capture_output=True, text=True)
    log("rfdetr install:", result.stdout.strip() or "ok")
    check = subprocess.run([str(python), "-c", "import rfdetr.training, pycocotools; print('ok')"], capture_output=True, text=True)
    if check.returncode != 0:
        log("rfdetr import check failed:", check.stderr[-800:])
        return {"error": "RF-DETR could not be installed: " + check.stderr.strip().splitlines()[-1]}
    build_coco()
    stage = Path("/tmp/rfdetr_stage.py")
    stage.write_text(RFDETR_STAGE)
    config = Path("/tmp/rfdetr_config.json")
    config.write_text(json.dumps({"output_dir": str(out), "dataset_dir": str(COCO), "epochs": settings["epochs"],
                                  "batch": settings["batch"], "accum": settings["accum"], "classes": CLASSES,
                                  "waste_ids": sorted(WASTE_IDS), "items": str(RESULTS / "image_items.json"),
                                  "result": str(result_path)}))
    status = {}
    if not (out / "done.json").exists():
        hours = min(settings["hours"], hours_left() - CONFIG["reserve_h"])
        if hours < 0.05:
            return {"error": "no time left for RF-DETR"}
        log(f"rfdetr_nano: training for up to {hours:.2f} h")
        try:
            subprocess.run([str(python), str(stage), str(config), "train"], timeout=hours * 3600, check=True)
        except subprocess.TimeoutExpired:
            status["stopped"] = "time budget reached; evaluated the latest checkpoint"
            log("rfdetr_nano: time budget reached")
        except subprocess.CalledProcessError as error:
            status["train_error"] = f"exit {error.returncode}"
            log(f"rfdetr_nano: training failed ({error.returncode})")
    free_memory()
    try:
        subprocess.run([str(python), str(stage), str(config), "eval"], timeout=max(600, min(2400, (hours_left() - 0.3) * 3600)), check=True)
    except Exception as error:
        status["eval_error"] = str(error)
        log(f"rfdetr_nano: evaluation failed: {error}")
        return status
    result = json.loads(result_path.read_text())
    result.update(status)
    onnx = [Path(path) for path in result.get("onnx", [])]
    if onnx:
        export_dir = EXPORT / "rfdetr_nano"
        export_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(onnx[0], export_dir / "model.onnx")
        try:
            result["cpu_onnx"] = benchmark_onnx(export_dir / "model.onnx", 384, CONFIG["bench_iters"])
        except Exception as error:
            result["bench_error"] = str(error)
    return result


# --------------------------------------------------------------------------------------------------------------
# 5. Comparison and report
# --------------------------------------------------------------------------------------------------------------

def classify(name, val_scores, test_scores, items, cpu_ms):
    import numpy as np
    from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score

    y_val = np.array([row["label"] for row in items["val"]])
    y_test = np.array([row["label"] for row in items["test"]])
    val_scores, test_scores = np.asarray(val_scores, float), np.asarray(test_scores, float)
    # Threshold picked on val (best F1), then applied unchanged to test.
    candidates = np.unique(val_scores)
    best = max(candidates, key=lambda t: f1_score(y_val, val_scores >= t, zero_division=0)) if candidates.size else 0.5
    predicted = test_scores >= best
    external = np.array([row["source"] == "watertrash_external" for row in items["test"]])
    clean = np.array([row["source"] == "intel_clean" for row in items["test"]])
    return {
        "method": name,
        "auroc": float(roc_auc_score(y_test, test_scores)) if len(set(y_test)) > 1 else None,
        "average_precision": float(average_precision_score(y_test, test_scores)),
        "threshold": float(best),
        "precision": float(precision_score(y_test, predicted, zero_division=0)),
        "recall": float(recall_score(y_test, predicted, zero_division=0)),
        "f1": float(f1_score(y_test, predicted, zero_division=0)),
        "external_recall": float(predicted[external].mean()) if external.any() else None,
        "clean_scene_false_alarm": float(predicted[clean].mean()) if clean.any() else None,
        "cpu_ms_per_image": cpu_ms,
    }


def hybrid(name, detector, clip, items, cpu_ms):
    """Logistic fusion of the detector's strongest box, its box count and CLIP's waste probability."""
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    def features(split):
        det = np.asarray(detector[split], float)
        return np.column_stack([det[:, 0], np.log1p(det[:, 1]), np.asarray(clip[split], float)])

    y_val = np.array([row["label"] for row in items["val"]])
    model = LogisticRegression(class_weight="balanced", max_iter=1000).fit(features("val"), y_val)
    result = classify(name, model.predict_proba(features("val"))[:, 1], model.predict_proba(features("test"))[:, 1], items, cpu_ms)
    result["weights"] = {"bias": float(model.intercept_[0]), "det_max": float(model.coef_[0][0]),
                         "log_box_count": float(model.coef_[0][1]), "clip_waste": float(model.coef_[0][2])}
    return result


def fmt(value, digits=3):
    return "–" if value is None else (f"{value:.{digits}f}" if isinstance(value, float) else str(value))


def write_report(results):
    lines = ["# TerraLink waste detection: model comparison", "",
             f"Mode: `{MODE}` · image size {CONFIG['imgsz']} · run time {(time.time() - START) / 3600:.2f} h", "",
             "## Detectors (merged test split)", "",
             "| Model | Params (M) | GFLOPs | mAP50 | mAP50-95 | Waste mAP50 | TACO | RiverRevive | RFT | CPU ONNX ms | Size MB |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for name, data in results["detectors"].items():
        test, by_source, cpu = data.get("test", {}), data.get("test_by_source", {}), data.get("cpu_onnx", {})
        lines.append(f"| {name} | {fmt(data.get('params_m'), 1)} | {fmt(data.get('gflops'), 1)} | {fmt(test.get('map50'))} | "
                     f"{fmt(test.get('map50_95'))} | {fmt(test.get('waste_map50'))} | {fmt(by_source.get('taco', {}).get('map50'))} | "
                     f"{fmt(by_source.get('riverrevive', {}).get('map50'))} | {fmt(by_source.get('rft', {}).get('map50'))} | "
                     f"{fmt(cpu.get('median_ms'), 1)} | {fmt(cpu.get('size_mb'), 1)} |")
    lines += ["", "## Does this photo show waste? (image level, test split)", "",
              "Thresholds are chosen on the val split and applied unchanged to test. External recall is on web photos of "
              "polluted waterways that no model trained on. Clean-scene false alarms are on Intel scene photos.", "",
              "| Method | AUROC | AP | Precision | Recall | F1 | External recall | Clean false alarms | CPU ms |",
              "|---|---|---|---|---|---|---|---|---|"]
    for row in sorted(results["image_level"], key=lambda item: -(item.get("f1") or 0)):
        lines.append(f"| {row['method']} | {fmt(row['auroc'])} | {fmt(row['average_precision'])} | {fmt(row['precision'])} | "
                     f"{fmt(row['recall'])} | {fmt(row['f1'])} | {fmt(row['external_recall'])} | "
                     f"{fmt(row['clean_scene_false_alarm'])} | {fmt(row['cpu_ms_per_image'], 1)} |")
    lines += ["", "## Dataset", "", "```", json.dumps(results["dataset"], indent=1), "```", "",
              "## Notes", ""] + [f"- {note}" for note in results["notes"]]
    (RESULTS / "report.md").write_text("\n".join(lines) + "\n")
    log("report written")


def main():
    results = {"mode": MODE, "config": CONFIG, "classes": CLASSES, "detectors": {}, "image_level": [], "notes": []}
    install()
    stats, items = build_dataset()
    results["dataset"] = stats
    save_results(results)

    baseline, baseline_ms = score_baselines(items)
    results["image_level"] += [
        classify("Current app heuristic (colour/texture)", baseline["heuristic"]["val"], baseline["heuristic"]["test"], items, baseline_ms["heuristic"]),
        classify("CLIP ViT-B/32 zero-shot (current app)", baseline["clip"]["val"], baseline["clip"]["test"], items, baseline_ms["clip"]),
    ]
    save_results(results)

    plan = CONFIG["yolo"]
    for index, (name, weights, hours, batch) in enumerate(plan):
        later = sum(item[2] for item in plan[index + 1:]) + CONFIG["rfdetr"]["hours"]
        try:
            run_dir = train_yolo(name, weights, hours, batch, later)
            if run_dir is None:
                results["notes"].append(f"{name} was skipped: not enough time left.")
                continue
            data = evaluate_yolo(name, run_dir, items)
            results["detectors"][name] = {key: value for key, value in data.items() if key != "image_scores"}
            detector_ms = (data.get("cpu_onnx") or {}).get("median_ms")
            results["image_level"].append(classify(f"{name} detector", [s[0] for s in data["image_scores"]["val"]],
                                                   [s[0] for s in data["image_scores"]["test"]], items, detector_ms))
            results["image_level"].append(hybrid(f"Hybrid: {name} + CLIP", data["image_scores"], baseline["clip"], items,
                                                 (detector_ms or 0) + baseline_ms["clip"]))
        except Exception as error:
            log(f"{name} failed:\n{traceback.format_exc()}")
            results["notes"].append(f"{name} failed: {error}")
        save_results(results)
        write_report(results)

    try:
        data = run_rfdetr(items)
        if "image_scores" in data:
            detector_ms = (data.get("cpu_onnx") or {}).get("median_ms")
            results["image_level"].append(classify("rfdetr_nano detector", [s[0] for s in data["image_scores"]["val"]],
                                                   [s[0] for s in data["image_scores"]["test"]], items, detector_ms))
            results["image_level"].append(hybrid("Hybrid: rfdetr_nano + CLIP", data["image_scores"], baseline["clip"], items,
                                                 (detector_ms or 0) + baseline_ms["clip"]))
        results["detectors"]["rfdetr_nano"] = {key: value for key, value in data.items() if key != "image_scores"}
    except Exception as error:
        log(f"RF-DETR stage failed:\n{traceback.format_exc()}")
        results["notes"].append(f"rfdetr_nano failed: {error}")

    results["notes"] += [
        "CPU times are ONNX Runtime on Kaggle's CPU with all its threads, at batch 1; a recent laptop CPU is usually as fast or faster.",
        "YOLO26 and YOLO11 are Ultralytics models under AGPL-3.0; RF-DETR is Apache-2.0.",
        "The heuristic score is min(peak/22, clutter/0.4); the app's own rule is the same score >= 1.",
    ]
    save_results(results)
    write_report(results)
    shutil.copy(DATA / "data.yaml", RESULTS / "data.yaml")
    log("done")


if __name__ == "__main__":
    main()
