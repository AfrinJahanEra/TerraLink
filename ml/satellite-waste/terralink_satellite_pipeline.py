"""
TerraLink satellite waste detection: train, test and compare Sentinel-2 / Sentinel-1 models on Kaggle.

The work is split into two notebooks that run at the same time on two Kaggle accounts:

  Part A  baselines and CNNs
          Floating Debris Index threshold, Random Forest, U-Net (ResNet-34), SegFormer-B0, MariNeXt
          (a PyTorch port of the MADOS paper's model), the published marinedebrisdetector U-Net++
          (as released and fine-tuned), and U-Nets trained on one dataset and tested on the other.
  Part B  geospatial foundation models and radar
          Prithvi-EO-2.0 100M, TerraMind v1 base, an SSL4EO-S12 ResNet-50, and a Sentinel-1 radar
          oil-slick U-Net trained on the SOS dataset.

Optical data: MARIDA and MADOS (Sentinel-2, CC BY 4.0, downloaded from Zenodo), merged into five classes:
debris, floating vegetation (Sargassum, algae, natural organic material; the stand-in for water hyacinth),
oil, water (clear, turbid and sediment-laden) and other (ships, foam, waves, clouds). The official test
splits are kept, and training patches that overlap a test patch of the other dataset are dropped.

Bangladesh: each trained model also runs on dry-season Sentinel-2 crops of eight Bangladesh sites (coast,
big rivers, city rivers, a city lake, a haor). There are no labels for these, so they are a visual check only.

How it runs: the main process prepares the data and never imports torch. Each model trains in its own
forked process on one GPU (Kaggle's T4 x2 gives two), with its own time budget, so a crash or a slow model
cannot take the run down. Every model saves last.pt each epoch, best.pt when validation improves and
done.json when finished. A later run that attaches this notebook's output skips finished models and resumes
unfinished ones.

MODE and PART are set by push.sh.
"""
import gc
import glob
import json
import math
import multiprocessing as mp
import os
import random
import shutil
import subprocess
import sys
import time
import traceback
import zipfile
from pathlib import Path

import numpy as np

MODE = "full"
PART = "a"

START = time.time()
INPUT = Path("/kaggle/input")
WORK = Path("/kaggle/working")
TMP = Path("/tmp/sat")
RAW = TMP / "raw"
RUNS = WORK / "runs"
RESULTS = WORK / "results"
MODELS = WORK / "models"
LOG_FILE = WORK / "pipeline.log"
VENV = Path("/tmp/tt_venv")

for folder in (TMP, RAW, RUNS, RESULTS, MODELS):
    folder.mkdir(parents=True, exist_ok=True)

SMOKE = MODE == "smoke"

# --------------------------------------------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------------------------------------------

# Jobs: name -> settings. hours is the training budget; evaluation runs after it.
JOBS_A = {
    "unet_r34": dict(arch="unet_r34", task="multi", train_on="both", hours=1.5, lr=3e-4, batch=16),
    "segformer_b0": dict(arch="segformer_b0", task="multi", train_on="both", hours=1.5, lr=2e-4, batch=16),
    "marinext": dict(arch="marinext", task="multi", train_on="both", hours=1.9, lr=3e-4, batch=16),
    "mdd_unetpp_zeroshot": dict(arch="mdd_unetpp", task="debris", train_on="none", hours=0.0, lr=0, batch=16),
    "mdd_unetpp_finetuned": dict(arch="mdd_unetpp", task="debris", train_on="both", hours=0.9, lr=1e-4, batch=16),
    "unet_r34_marida_only": dict(arch="unet_r34", task="multi", train_on="marida", hours=0.6, lr=3e-4, batch=16),
    "unet_r34_mados_only": dict(arch="unet_r34", task="multi", train_on="mados", hours=0.6, lr=3e-4, batch=16),
}
JOBS_B = {
    "prithvi_eo2_100m": dict(arch="tt_prithvi", task="multi", train_on="both", hours=2.6, lr=1e-4, batch=8, venv=True),
    "terramind_v1_base": dict(arch="tt_terramind", task="multi", train_on="both", hours=2.6, lr=1e-4, batch=8, venv=True),
    "ssl4eo_resnet50": dict(arch="tt_ssl4eo", task="multi", train_on="both", hours=1.6, lr=2e-4, batch=16, venv=True),
    "sar_oil_unet_r34": dict(arch="sar_unet", task="oil_sar", train_on="sos", hours=1.2, lr=3e-4, batch=16),
}
JOBS = JOBS_A if PART == "a" else JOBS_B

CONFIG = {
    # Part A runs on the account with 9 h 43 m of GPU left, so it stops itself well before that.
    "budget_h": (8.2 if PART == "a" else 10.5),
    "reserve_h": 0.7,  # kept back for benchmarks and the report
    "eval_grace_h": 0.35,  # each job's evaluation time after training
    "bench_iters": 30,
    "rf_pixels_per_class": 40000,
    "subset": None,
}
if SMOKE:
    CONFIG.update(budget_h=1.3, reserve_h=0.25, eval_grace_h=0.1, bench_iters=3, rf_pixels_per_class=2000,
                  subset={"train": 24, "val": 8, "test": 8})
    for job in JOBS.values():
        job["hours"] = 0.04 if job["hours"] else 0.0

CLASSES = ["debris", "floating_vegetation", "oil", "water", "other"]
K = len(CLASSES)
DEBRIS, VEG, OIL, WATER = 0, 1, 2, 3
# MARIDA: 1 Marine Debris, 2 Dense Sargassum, 3 Sparse Sargassum, 4 Natural Organic Material, 5 Ship, 6 Clouds,
# 7 Marine Water, 8 Sediment-Laden Water, 9 Foam, 10 Turbid Water, 11 Shallow Water, 12 Waves, 13 Cloud Shadows,
# 14 Wakes, 15 Mixed Water.
MARIDA_MAP = {1: 0, 2: 1, 3: 1, 4: 1, 5: 4, 6: 4, 7: 3, 8: 3, 9: 4, 10: 3, 11: 3, 12: 4, 13: 4, 14: 4, 15: 3}
# MADOS: 1 Marine Debris, 2 Dense Sargassum, 3 Sparse Floating Algae, 4 Natural Organic Material, 5 Ship, 6 Oil Spill,
# 7 Marine Water, 8 Sediment-Laden Water, 9 Foam, 10 Turbid Water, 11 Shallow Water, 12 Waves & Wakes,
# 13 Oil Platform, 14 Jellyfish, 15 Sea snot.
MADOS_MAP = {1: 0, 2: 1, 3: 1, 4: 1, 5: 4, 6: 2, 7: 3, 8: 3, 9: 4, 10: 3, 11: 3, 12: 4, 13: 4, 14: 4, 15: 4}

# Band order used everywhere: B1 B2 B3 B4 B5 B6 B7 B8 B8A B11 B12 (MARIDA and MADOS both carry these 11).
BANDS = ["B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
TT_BANDS = ["COASTAL_AEROSOL", "BLUE", "GREEN", "RED", "RED_EDGE_1", "RED_EDGE_2", "RED_EDGE_3", "NIR_BROAD",
            "NIR_NARROW", "SWIR_1", "SWIR_2"]
PRITHVI_IDX = [1, 2, 3, 8, 9, 10]  # BLUE GREEN RED NIR_NARROW SWIR_1 SWIR_2
EARTH_SEARCH_ASSETS = ["coastal", "blue", "green", "red", "rededge1", "rededge2", "rededge3", "nir", "nir08",
                       "swir16", "swir22"]
PATCH = 256
CROP = 224
WINDOWS = [(0, 0), (0, 32), (32, 0), (32, 32)]  # four 224 px windows cover a 256 px patch

ZENODO = {
    "marida": "https://zenodo.org/api/records/5151941/files/MARIDA.zip/content",
    "mados": "https://zenodo.org/api/records/10664073/files/MADOS.zip/content",
}
MDD_CKPT = ("https://marinedebrisdetector.s3.eu-central-1.amazonaws.com/checkpoints/unet%2B%2B1/"
            "epoch=54-val_loss=0.50-auroc=0.987.ckpt")
STAC = "https://earth-search.aws.element84.com/v1/search"
# Approximate centres; each crop is 2.56 km square. Preview only, no labels.
SITES = [
    ("karnaphuli_mouth", "Karnaphuli River mouth, Chattogram", 22.235, 91.820),
    ("buriganga_sadarghat", "Buriganga at Sadarghat, Dhaka", 23.705, 90.410),
    ("gulshan_lake", "Gulshan-Baridhara Lake, Dhaka", 23.792, 90.418),
    ("sitakunda_coast", "Sitakunda ship-breaking coast", 22.440, 91.705),
    ("coxs_bazar", "Cox's Bazar beach", 21.430, 91.968),
    ("meghna_chandpur", "Meghna at Chandpur", 23.230, 90.635),
    ("padma_mawa", "Padma at Mawa", 23.460, 90.255),
    ("tanguar_haor", "Tanguar Haor, Sunamganj", 25.150, 91.070),
]
if SMOKE:
    SITES = SITES[:2]


def log(*parts):
    line = f"[{(time.time() - START) / 3600:5.2f}h] " + " ".join(str(part) for part in parts)
    print(line, flush=True)
    with LOG_FILE.open("a") as handle:
        handle.write(line + "\n")


def hours_left():
    return CONFIG["budget_h"] - (time.time() - START) / 3600


def sh(command, check=False):
    log("$", command)
    return subprocess.run(command, shell=True, check=check)


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


# --------------------------------------------------------------------------------------------------------------
# 0. Environment
# --------------------------------------------------------------------------------------------------------------

def install():
    sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader")
    sh("free -g | head -2; nproc; df -h /kaggle/working /tmp | tail -2")
    sh("pip install -q segmentation-models-pytorch onnx onnxruntime 2>&1 | tail -n 2")
    sh("python -c \"import torch, segmentation_models_pytorch as s; print('torch', torch.__version__, 'smp', s.__version__)\"")
    if PART == "b":
        # TerraTorch goes into its own venv that still sees Kaggle's packages, so nothing it pulls in can
        # change the environment the other jobs run in. --without-pip: Kaggle lacks ensurepip.
        if not (VENV / "bin" / "python").exists():
            sh(f"{sys.executable} -m venv --without-pip --system-site-packages {VENV}")
        sh(f"{VENV}/bin/python -m pip install -q terratorch==1.2.14 2>&1 | tail -n 3")
        sh(f"{VENV}/bin/python -c \"import terratorch, torch; print('terratorch', terratorch.__version__, 'torch', torch.__version__)\"")


def gpu_count():
    try:
        out = subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout
        return max(1, sum(1 for line in out.splitlines() if line.startswith("GPU ")))
    except Exception:
        return 1


# --------------------------------------------------------------------------------------------------------------
# 1. Data
# --------------------------------------------------------------------------------------------------------------

def download(url, dest, tries=4):
    import requests

    dest = Path(dest)
    if dest.exists() and dest.with_suffix(".ok").exists():
        return dest
    for attempt in range(tries):
        try:
            have = dest.stat().st_size if dest.exists() else 0
            headers = {"Range": f"bytes={have}-"} if have else {}
            with requests.get(url, stream=True, timeout=120, headers=headers) as response:
                if response.status_code == 416:
                    break
                response.raise_for_status()
                mode = "ab" if have and response.status_code == 206 else "wb"
                done = have if mode == "ab" else 0
                next_log = done + 500e6
                with open(dest, mode) as handle:
                    for chunk in response.iter_content(8 << 20):
                        handle.write(chunk)
                        done += len(chunk)
                        if done > next_log:
                            log(f"  {dest.name}: {done / 1e9:.1f} GB")
                            next_log += 500e6
            break
        except Exception as error:
            log(f"  download attempt {attempt + 1} failed: {error}")
            time.sleep(10 * (attempt + 1))
    else:
        raise RuntimeError(f"could not download {url}")
    dest.with_suffix(".ok").write_text("ok")
    return dest


def fetch_dataset(name):
    """Downloads and unzips MARIDA or MADOS from Zenodo, returns the folder holding splits/."""
    target = RAW / name
    marker = target / ".extracted"
    if not marker.exists():
        log(f"downloading {name} from Zenodo")
        archive = download(ZENODO[name], RAW / f"{name}.zip")
        log(f"extracting {name}")
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(target)
        archive.unlink()
        marker.write_text("ok")
    for split_file in target.rglob("train_X.txt"):
        if split_file.parent.name == "splits":
            return split_file.parent.parent
    raise RuntimeError(f"{name}: no splits/train_X.txt found")


def read_split(root, split):
    path = root / "splits" / f"{split}_X.txt"
    names = [line.strip() for line in path.read_text().splitlines() if line.strip()]
    if CONFIG["subset"]:
        names = names[: CONFIG["subset"][split]]
    return names


def bounds_lonlat(path):
    import rasterio
    from rasterio.warp import transform_bounds

    with rasterio.open(path) as src:
        if src.crs is None or src.crs.to_string() in ("", "+proj=latlong"):
            return None
        return list(transform_bounds(src.crs, "EPSG:4326", *src.bounds))


def marida_records(root):
    records = []
    for split in ("train", "val", "test"):
        for entry in read_split(root, split):
            folder = "S2_" + "_".join(entry.split("_")[:-1])
            image = root / "patches" / folder / f"S2_{entry}.tif"
            mask = root / "patches" / folder / f"S2_{entry}_cl.tif"
            if image.exists() and mask.exists():
                records.append(dict(dataset="marida", split=split, name=entry, image=str(image), mask=str(mask)))
    return records


def mados_records(root):
    records = []
    for split in ("train", "val", "test"):
        for entry in read_split(root, split):
            scene, crop = entry.rsplit("_", 1)
            mask = root / scene / "10" / f"{scene}_L2R_cl_{crop}.tif"
            bands = glob.glob(str(root / scene / "*" / f"*L2R_rhorc*_{crop}.tif"))
            bands = sorted(bands, key=lambda path: int(path.split("_")[-2]))
            if mask.exists() and len(bands) == 11:
                records.append(dict(dataset="mados", split=split, name=entry, bands=bands, mask=str(mask)))
    return records


def read_marida(record):
    import rasterio

    with rasterio.open(record["image"]) as src:
        image = src.read().astype(np.float32)
    with rasterio.open(record["mask"]) as src:
        raw = src.read(1)
    return image, raw, MARIDA_MAP


def read_mados(record):
    import rasterio
    from rasterio.enums import Resampling

    layers = []
    for band in record["bands"]:
        factor = int(Path(band).parent.name) // 10
        with rasterio.open(band) as src:
            layers.append(src.read(1, out_shape=(src.height * factor, src.width * factor),
                                   resampling=Resampling.nearest).astype(np.float32))
    size = min(layer.shape[0] for layer in layers), min(layer.shape[1] for layer in layers)
    image = np.stack([layer[: size[0], : size[1]] for layer in layers])
    with rasterio.open(record["mask"]) as src:
        raw = src.read(1)
    return image, raw, MADOS_MAP


def overlaps(a, b):
    return a and b and a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def prepare_optical():
    """Builds /tmp/sat/X.npy (N, 11, 256, 256) float16 reflectance and Y.npy (N, 256, 256) int8 labels."""
    meta_path = TMP / "meta.json"
    if meta_path.exists():
        return json.loads(meta_path.read_text())

    marida_root, mados_root = fetch_dataset("marida"), fetch_dataset("mados")
    records = marida_records(marida_root) + mados_records(mados_root)
    counts = {}
    for record in records:
        key = f"{record['dataset']}_{record['split']}"
        counts[key] = counts.get(key, 0) + 1
    log("patches found:", counts)

    # Leakage guard: drop train/val patches that overlap a test patch of the other dataset.
    for record in records:
        record["bounds"] = bounds_lonlat(record["mask"])
    tests = [r for r in records if r["split"] == "test" and r["bounds"]]
    dropped = 0
    kept = []
    for record in records:
        if record["split"] != "test" and record["bounds"] and any(
                t["dataset"] != record["dataset"] and overlaps(record["bounds"], t["bounds"]) for t in tests):
            dropped += 1
            continue
        kept.append(record)
    georeferenced = sum(1 for r in records if r["bounds"])
    log(f"leakage guard: {georeferenced}/{len(records)} patches georeferenced, {dropped} train/val patches dropped")
    records = kept

    n = len(records)
    X = np.lib.format.open_memmap(TMP / "X.npy", mode="w+", dtype=np.float16, shape=(n, 11, PATCH, PATCH))
    Y = np.lib.format.open_memmap(TMP / "Y.npy", mode="w+", dtype=np.int8, shape=(n, PATCH, PATCH))
    fill = np.array([0.058, 0.052, 0.044, 0.036, 0.034, 0.037, 0.040, 0.036, 0.040, 0.027, 0.020], np.float32)
    meta = []
    raw_classes = {"marida": {}, "mados": {}}
    for i, record in enumerate(records):
        image, raw, mapping = (read_marida if record["dataset"] == "marida" else read_mados)(record)
        h, w = min(image.shape[1], PATCH), min(image.shape[2], PATCH)
        image = image[:, :h, :w]
        bad = ~np.isfinite(image)
        image[bad] = np.broadcast_to(fill[:, None, None], image.shape)[bad]
        canvas = np.broadcast_to(fill[:, None, None], (11, PATCH, PATCH)).copy()
        canvas[:, :h, :w] = np.clip(image, -0.1, 1.5)
        X[i] = canvas.astype(np.float16)
        label = np.full((PATCH, PATCH), -1, np.int8)
        raw = raw[:h, :w]
        for value in np.unique(raw):
            value = int(value)
            raw_classes[record["dataset"]][value] = raw_classes[record["dataset"]].get(value, 0) + int((raw == value).sum())
            if value in mapping:
                label[:h, :w][raw == value] = mapping[value]
        Y[i] = label
        meta.append(dict(dataset=record["dataset"], split=record["split"], name=record["name"], h=h, w=w))
        if i % 500 == 0:
            log(f"  packed {i}/{n}")
    X.flush()
    Y.flush()
    del X, Y

    # Band statistics from training patches (valid area only).
    X = np.load(TMP / "X.npy", mmap_mode="r")
    train_ids = [i for i, m in enumerate(meta) if m["split"] == "train"]
    sample = random.Random(0).sample(train_ids, min(300, len(train_ids)))
    values = np.concatenate([X[i, :, : meta[i]["h"], : meta[i]["w"]].reshape(11, -1).astype(np.float32)[:, ::7]
                             for i in sample], axis=1)
    stats = {"mean": values.mean(1).tolist(), "std": (values.std(1) + 1e-6).tolist()}
    Y = np.load(TMP / "Y.npy", mmap_mode="r")
    freq = np.zeros(K)
    for i in train_ids:
        labels = Y[i][Y[i] >= 0]
        freq += np.bincount(labels, minlength=K)[:K]
    info = dict(records=meta, stats=stats, train_class_pixels=freq.tolist(), counts=counts,
                leakage_dropped=dropped, georeferenced=georeferenced, raw_classes=raw_classes)
    write_json(meta_path, info)
    write_json(RESULTS / "data.json", {k: v for k, v in info.items() if k != "records"})
    log("class pixels in train:", dict(zip(CLASSES, freq.astype(int).tolist())))
    shutil.rmtree(RAW, ignore_errors=True)
    return info


def prepare_sar():
    """Packs the SOS Sentinel-1 oil-spill set (dataset/{train,test}/sentinel/{image,label})."""
    from PIL import Image

    meta_path = TMP / "sar_meta.json"
    if meta_path.exists():
        return json.loads(meta_path.read_text())
    roots = [p.parent.parent for p in INPUT.rglob("sentinel/image") if p.parent.parent.name in ("train", "test")]
    base = {root.name: root / "sentinel" for root in roots}
    if "train" not in base or "test" not in base:
        raise RuntimeError("SOS dataset not attached")
    items = []
    for split in ("train", "test"):
        images = sorted((base[split] / "image").glob("*"))
        if SMOKE:
            images = images[:40]
        for image in images:
            labels = list((base[split] / "label").glob(image.stem + ".*"))
            if labels:
                items.append((split, image, labels[0]))
    scale = max(np.array(Image.open(lab).convert("L")).max() for _, _, lab in items[:200])
    rng = random.Random(0)
    n = len(items)
    X = np.lib.format.open_memmap(TMP / "SX.npy", mode="w+", dtype=np.uint8, shape=(n, 1, PATCH, PATCH))
    Y = np.lib.format.open_memmap(TMP / "SY.npy", mode="w+", dtype=np.int8, shape=(n, PATCH, PATCH))
    meta = []
    for i, (split, image, label) in enumerate(items):
        img = Image.open(image).convert("L").resize((PATCH, PATCH), Image.BILINEAR)
        lab = Image.open(label).convert("L").resize((PATCH, PATCH), Image.NEAREST)
        X[i, 0] = np.array(img)
        Y[i] = (np.array(lab) > scale / 2).astype(np.int8)
        if split == "train" and rng.random() < 0.1:
            split = "val"
        meta.append(dict(dataset="sos", split=split, name=image.stem, h=PATCH, w=PATCH))
    X.flush()
    Y.flush()
    sample = np.load(TMP / "SX.npy", mmap_mode="r")[[i for i, m in enumerate(meta) if m["split"] == "train"][:500]]
    stats = {"mean": [float(sample.mean() / 255)], "std": [float(sample.std() / 255 + 1e-6)]}
    oil = float(np.load(TMP / "SY.npy", mmap_mode="r").mean())
    info = dict(records=meta, stats=stats, label_scale=int(scale), oil_fraction=oil,
                counts={s: sum(1 for m in meta if m["split"] == s) for s in ("train", "val", "test")})
    write_json(meta_path, info)
    log("SOS sentinel patches:", info["counts"], f"oil pixel share {oil:.3f}")
    return info


def prepare_bangladesh():
    """Dry-season Sentinel-2 L2A crops (Earth Search, Sen2Cor reflectance) of the Bangladesh sites."""
    import requests
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import transform

    out = TMP / "bd"
    out.mkdir(exist_ok=True)
    os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES",
                      GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="2")
    found = []
    for key, label, lat, lon in SITES:
        path = out / f"{key}.npz"
        if path.exists():
            found.append(json.loads(str(np.load(path)["meta"])))
            continue
        try:
            body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
                    "datetime": "2025-11-01T00:00:00Z/2026-03-31T23:59:59Z",
                    "query": {"eo:cloud_cover": {"lt": 10}},
                    "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}], "limit": 5}
            items = requests.post(STAC, json=body, timeout=60).json()["features"]
            item = items[0]
            props = item["properties"]
            epsg = props.get("proj:epsg") or int(str(props.get("proj:code", "")).split(":")[-1])
            xs, ys = transform("EPSG:4326", f"EPSG:{epsg}", [lon], [lat])
            half = PATCH * 10 / 2
            box = (xs[0] - half, ys[0] - half, xs[0] + half, ys[0] + half)
            dns = []
            for asset in EARTH_SEARCH_ASSETS:
                with rasterio.open(item["assets"][asset]["href"]) as src:
                    dns.append(src.read(1, window=src.window(*box), out_shape=(PATCH, PATCH),
                                        resampling=Resampling.bilinear, boundless=True, fill_value=0).astype(np.float32))
            # Like the app (sentinel.js detectOffset): the catalogue lists a -0.1 offset, but many files are already
            # harmonised. Only subtract it when the darkest valid values sit above 1000.
            nir = dns[7][dns[7] > 0]
            offset = -0.1 if nir.size and np.percentile(nir, 0.5) >= 1000 else 0.0
            layers = []
            for dn in dns:
                layer = dn * 1e-4 + offset
                layer[dn == 0] = np.nan
                layers.append(layer)
            with rasterio.open(item["assets"]["scl"]["href"]) as src:
                scl = src.read(1, window=src.window(*box), out_shape=(PATCH, PATCH),
                               resampling=Resampling.nearest, boundless=True, fill_value=0)
            image = np.stack(layers)
            image = np.where(np.isfinite(image), np.clip(image, -0.1, 1.5), 0).astype(np.float32)
            info = dict(key=key, label=label, item=item["id"], date=props.get("datetime", "")[:10],
                        cloud=props.get("eo:cloud_cover"), offset=offset)
            np.savez_compressed(path, x=image, scl=scl, meta=json.dumps(info))
            found.append(info)
            log(f"  Bangladesh {key}: {info['item']} ({info['date']}, cloud {info['cloud']:.1f}%)")
        except Exception as error:
            log(f"  Bangladesh {key}: no scene ({error})")
    write_json(RESULTS / "bangladesh_scenes.json", found)
    return found


# --------------------------------------------------------------------------------------------------------------
# 2. Metrics (numpy, shared)
# --------------------------------------------------------------------------------------------------------------

def binary_scores(truth, pred):
    tp = int(np.sum(truth & pred))
    fp = int(np.sum(~truth & pred))
    fn = int(np.sum(truth & ~pred))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    iou = tp / (tp + fp + fn) if tp + fp + fn else 0.0
    return dict(precision=precision, recall=recall, f1=f1, iou=iou, support=int(truth.sum()))


def average_precision(truth, score):
    from sklearn.metrics import average_precision_score

    if truth.sum() == 0:
        return None
    if len(truth) > 3_000_000:
        keep = np.random.default_rng(0).choice(len(truth), 3_000_000, replace=False)
        truth, score = truth[keep], score[keep]
    return float(average_precision_score(truth, score))


def segmentation_metrics(y, pred, debris_score=None):
    """y: labels (-1 ignored), pred: class ids. Returns per-class and debris-focused numbers."""
    keep = y >= 0
    y, pred = y[keep].astype(np.int64), pred[keep].astype(np.int64)
    out = {"pixels": int(len(y)), "per_class": {}}
    f1s = []
    for c, name in enumerate(CLASSES):
        s = binary_scores(y == c, pred == c)
        out["per_class"][name] = s
        if s["support"]:
            f1s.append(s["f1"])
    out["macro_f1"] = float(np.mean(f1s)) if f1s else 0.0
    out["debris"] = out["per_class"]["debris"]
    water = y == WATER
    out["water_flagged_as_debris"] = float((pred[water] == DEBRIS).mean()) if water.any() else None
    if debris_score is not None:
        out["debris"]["ap"] = average_precision(y == DEBRIS, debris_score[keep])
    return out


def debris_only_metrics(y, flag, score=None):
    """For binary debris models: debris vs everything else on labelled pixels."""
    keep = y >= 0
    y, flag = y[keep], flag[keep].astype(bool)
    out = {"pixels": int(len(y)), "debris": binary_scores(y == DEBRIS, flag)}
    water = y == WATER
    out["water_flagged_as_debris"] = float(flag[water].mean()) if water.any() else None
    if score is not None:
        out["debris"]["ap"] = average_precision(y == DEBRIS, score[keep])
    return out


def best_threshold(truth, score):
    best = (0.0, 0.5)
    for t in np.unique(np.quantile(score, np.linspace(0.5, 0.9995, 120))):
        s = binary_scores(truth, score >= t)["f1"]
        if s > best[0]:
            best = (s, float(t))
    return best[1]


def indices_of(meta, split, datasets):
    return [i for i, m in enumerate(meta) if m["split"] == split and m["dataset"] in datasets]


TEST_SETS = {"marida_test": ("marida",), "mados_test": ("mados",), "all_test": ("marida", "mados")}
TRAIN_ON = {"both": ("marida", "mados"), "marida": ("marida",), "mados": ("mados",), "sos": ("sos",), "none": ()}


# --------------------------------------------------------------------------------------------------------------
# 3. Baselines without a GPU: Floating Debris Index and Random Forest
# --------------------------------------------------------------------------------------------------------------

def fdi(x):
    """Biermann et al. 2020. x: (11, ...) reflectance in BANDS order."""
    nir, red2, swir1 = x[7], x[5], x[9]
    nir_prime = red2 + (swir1 - red2) * 10 * (832.9 - 664.8) / (1612.05 - 664.8)
    return nir - nir_prime


def features(x):
    """Per-pixel features for the Random Forest: 11 bands, NDVI, NDWI, FDI. x: (11, N)."""
    ndvi = (x[7] - x[3]) / (x[7] + x[3] + 1e-6)
    ndwi = (x[2] - x[7]) / (x[2] + x[7] + 1e-6)
    return np.concatenate([x, ndvi[None], ndwi[None], fdi(x)[None]]).T.astype(np.float32)


def labelled_pixels(ids, meta, X, Y, per_class=None, seed=0):
    rng = np.random.default_rng(seed)
    xs, ys = [], []
    for i in ids:
        y = np.asarray(Y[i])
        keep = y >= 0
        if keep.any():
            xs.append(np.asarray(X[i], np.float32)[:, keep])
            ys.append(y[keep])
    x, y = np.concatenate(xs, 1), np.concatenate(ys)
    if per_class:
        pick = []
        for c in range(K):
            where = np.flatnonzero(y == c)
            if len(where):
                pick.append(rng.choice(where, min(per_class, len(where)), replace=False))
        pick = np.concatenate(pick)
        x, y = x[:, pick], y[pick]
    return x, y


def run_baselines(info):
    from sklearn.ensemble import RandomForestClassifier

    meta = info["records"]
    X = np.load(TMP / "X.npy", mmap_mode="r")
    Y = np.load(TMP / "Y.npy", mmap_mode="r")
    both = ("marida", "mados")
    bd = sorted((TMP / "bd").glob("*.npz"))

    # FDI: one threshold, tuned for debris F1 on the validation split.
    out = RUNS / "fdi_threshold"
    if not (out / "done.json").exists():
        out.mkdir(parents=True, exist_ok=True)
        xv, yv = labelled_pixels(indices_of(meta, "val", both), meta, X, Y)
        threshold = best_threshold(yv == DEBRIS, fdi(xv))
        result = {"model": "fdi_threshold", "task": "debris", "threshold": threshold, "params": 0, "size_mb": 0, "tests": {}}
        for test, datasets in TEST_SETS.items():
            xt, yt = labelled_pixels(indices_of(meta, "test", datasets), meta, X, Y)
            score = fdi(xt)
            result["tests"][test] = debris_only_metrics(yt, score >= threshold, score)
        result["bangladesh"] = {}
        for path in bd:
            data = np.load(path)
            score = fdi(data["x"])
            flag = score >= threshold
            classes = np.where(flag, DEBRIS, WATER).astype(np.int8)
            np.save(out / f"bd_{path.stem}.npy", classes)
            result["bangladesh"][path.stem] = bangladesh_stats(classes, data["scl"], debris_only=True)
        start = time.time()
        for _ in range(20):
            fdi(np.random.rand(11, CROP, CROP).astype(np.float32)) > threshold
        result["cpu_ms"] = (time.time() - start) / 20 * 1000
        write_json(RESULTS / "fdi_threshold.json", result)
        write_json(out / "done.json", {"finished_at": time.time()})
        log(f"fdi_threshold: debris F1 {result['tests']['all_test']['debris']['f1']:.3f}")

    out = RUNS / "random_forest"
    if not (out / "done.json").exists():
        out.mkdir(parents=True, exist_ok=True)
        xr, yr = labelled_pixels(indices_of(meta, "train", both), meta, X, Y, per_class=CONFIG["rf_pixels_per_class"])
        start = time.time()
        forest = RandomForestClassifier(n_estimators=200, min_samples_leaf=2, n_jobs=-1, random_state=0,
                                        class_weight="balanced_subsample")
        forest.fit(features(xr), yr)
        log(f"random_forest: trained on {len(yr)} pixels in {time.time() - start:.0f}s")
        result = {"model": "random_forest", "task": "multi", "train_pixels": int(len(yr)), "params": 0, "tests": {}}
        for test, datasets in TEST_SETS.items():
            xt, yt = labelled_pixels(indices_of(meta, "test", datasets), meta, X, Y)
            proba = np.zeros((len(yt), K), np.float32)
            proba[:, forest.classes_] = forest.predict_proba(features(xt))
            result["tests"][test] = segmentation_metrics(yt, proba.argmax(1), proba[:, DEBRIS])
        result["bangladesh"] = {}
        for path in bd:
            data = np.load(path)
            pred = np.zeros((K, PATCH * PATCH), np.float32)
            pred[forest.classes_] = forest.predict_proba(features(data["x"].reshape(11, -1))).T
            classes = pred.argmax(0).reshape(PATCH, PATCH).astype(np.int8)
            np.save(out / f"bd_{path.stem}.npy", classes)
            result["bangladesh"][path.stem] = bangladesh_stats(classes, data["scl"])
        import pickle

        blob = pickle.dumps(forest)
        result["size_mb"] = len(blob) / 1e6
        (MODELS / "random_forest.pkl").write_bytes(blob)
        tile = np.random.rand(11, CROP * CROP).astype(np.float32)
        forest.set_params(n_jobs=4)
        start = time.time()
        for _ in range(3):
            forest.predict_proba(features(tile))
        result["cpu_ms"] = (time.time() - start) / 3 * 1000
        write_json(RESULTS / "random_forest.json", result)
        write_json(out / "done.json", {"finished_at": time.time()})
        log(f"random_forest: debris F1 {result['tests']['all_test']['debris']['f1']:.3f}, "
            f"macro F1 {result['tests']['all_test']['macro_f1']:.3f}")


def bangladesh_stats(classes, scl, debris_only=False):
    """Share of the scene's water pixels (Sen2Cor SCL class 6) that the model puts in each class."""
    water = scl == 6
    if not water.any():
        water = classes == WATER
    if not water.any():
        return {}
    area = classes[water]
    used = [DEBRIS] if debris_only else [c for c in range(K) if c != WATER]
    return {f"{CLASSES[c]}_share_of_water": float((area == c).mean()) for c in used}


# --------------------------------------------------------------------------------------------------------------
# 4. GPU jobs (each runs in its own forked process; torch is imported only here)
# --------------------------------------------------------------------------------------------------------------

def run_job(name, spec, gpu, deadline):
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu)
    if spec.get("venv"):
        for site in glob.glob(str(VENV / "lib" / "python*" / "site-packages")):
            sys.path.insert(0, site)
    try:
        Job(name, spec, deadline).run()
    except Exception:
        log(f"{name}: FAILED\n{traceback.format_exc()}")
        write_json(RESULTS / f"{name}.json", {"model": name, "error": traceback.format_exc()[-3000:]})


def build_network(spec, stats):
    """Returns an nn.Module that takes raw reflectance (or raw SAR 0..1) and returns logits (B, C, H, W)."""
    import torch
    from torch import nn

    arch, task = spec["arch"], spec["task"]
    classes = 1 if task in ("debris", "oil_sar") else K
    mean = torch.tensor(stats["mean"]).view(1, -1, 1, 1)
    std = torch.tensor(stats["std"]).view(1, -1, 1, 1)

    class Net(nn.Module):
        def __init__(self, core, prep):
            super().__init__()
            self.core, self.prep = core, prep
            self.register_buffer("mean", mean)
            self.register_buffer("std", std)

        def forward(self, x):
            if self.prep == "standard":
                x = (x - self.mean) / self.std
            elif self.prep == "prithvi":
                x = ((x - self.mean) / self.std)[:, PRITHVI_IDX]
            elif self.prep == "mdd":  # the published model wants 12 L2A bands; B9 is not in MARIDA/MADOS, so B8A stands in
                x = torch.cat([x[:, :9], x[:, 8:9], x[:, 9:]], 1)
            out = self.core(x)
            if hasattr(out, "output"):
                out = out.output
            if hasattr(out, "logits"):
                out = out.logits
            if out.shape[-1] != x.shape[-1]:
                out = nn.functional.interpolate(out, size=x.shape[-2:], mode="bilinear", align_corners=False)
            return out

    if arch == "unet_r34":
        import segmentation_models_pytorch as smp

        return Net(smp.Unet("resnet34", encoder_weights="imagenet", in_channels=11, classes=classes), "standard")
    if arch == "sar_unet":
        import segmentation_models_pytorch as smp

        return Net(smp.Unet("resnet34", encoder_weights="imagenet", in_channels=1, classes=1), "standard")
    if arch == "segformer_b0":
        from transformers import SegformerForSemanticSegmentation

        core = SegformerForSemanticSegmentation.from_pretrained(
            "nvidia/mit-b0", num_channels=11, num_labels=classes, ignore_mismatched_sizes=True)

        class HF(nn.Module):
            def __init__(self, model):
                super().__init__()
                self.model = model

            def forward(self, x):
                return self.model(pixel_values=x).logits

        return Net(HF(core), "standard")
    if arch == "marinext":
        return Net(MariNeXt(11, classes), "standard")
    if arch == "mdd_unetpp":
        import segmentation_models_pytorch as smp

        core = smp.UnetPlusPlus("resnet34", encoder_weights=None, in_channels=12, classes=1)
        path = TMP / "mdd_unetpp1.ckpt"
        if not path.exists():
            download(MDD_CKPT, path)
        try:
            ckpt = torch.load(path, map_location="cpu", weights_only=False)
        except ModuleNotFoundError:  # the Lightning checkpoint pickles Lightning objects
            subprocess.run(f"{sys.executable} -m pip install -q pytorch-lightning", shell=True)
            ckpt = torch.load(path, map_location="cpu", weights_only=False)
        state = {k[len("model."):]: v for k, v in ckpt["state_dict"].items() if k.startswith("model.")}
        missing, unexpected = core.load_state_dict(state, strict=False)
        log(f"marinedebrisdetector weights: {len(state)} tensors, missing {len(missing)}, unexpected {len(unexpected)}")
        net = Net(core, "mdd")
        net.published_threshold = float(ckpt["state_dict"].get("threshold", torch.tensor(0.5)))
        return net
    if arch.startswith("tt_"):
        from terratorch.models import EncoderDecoderFactory

        kwargs = dict(task="segmentation", backbone_pretrained=True, decoder="UperNetDecoder", decoder_channels=256,
                      num_classes=classes, head_dropout=0.1)
        if arch == "tt_prithvi":
            kwargs.update(backbone="prithvi_eo_v2_100_tl", backbone_bands=[TT_BANDS[i] for i in PRITHVI_IDX],
                          backbone_num_frames=1,
                          necks=[{"name": "SelectIndices", "indices": [2, 5, 8, 11]}, {"name": "ReshapeTokensToImage"},
                                 {"name": "LearnedInterpolateToPyramidal"}])
            prep = "prithvi"
        elif arch == "tt_terramind":
            kwargs.update(backbone="terramind_v1_base", backbone_modalities=["S2L2A"], backbone_bands={"S2L2A": TT_BANDS},
                          necks=[{"name": "SelectIndices", "indices": [2, 5, 8, 11]},
                                 {"name": "ReshapeTokensToImage", "remove_cls_token": False},
                                 {"name": "LearnedInterpolateToPyramidal"}])
            prep = "standard"
        else:
            # TorchGeo-style backbones take model_bands, named like the SSL4EO weights (B01 ... B12).
            kwargs.update(backbone="ssl4eos12_resnet50_sentinel2_all_moco",
                          backbone_model_bands=["B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12"])
            prep = "standard"
        return Net(EncoderDecoderFactory().build_model(**kwargs), prep)
    raise ValueError(arch)


class Job:
    def __init__(self, name, spec, deadline):
        import torch

        self.torch = torch
        self.name, self.spec, self.deadline = name, spec, deadline
        self.dir = RUNS / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sar = spec["task"] == "oil_sar"
        info = json.loads((TMP / ("sar_meta.json" if self.sar else "meta.json")).read_text())
        self.meta, self.stats = info["records"], info["stats"]
        self.X = np.load(TMP / ("SX.npy" if self.sar else "X.npy"), mmap_mode="r")
        self.Y = np.load(TMP / ("SY.npy" if self.sar else "Y.npy"), mmap_mode="r")
        self.freq = np.array(info.get("train_class_pixels", [1] * K), np.float64)
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        torch.backends.cudnn.benchmark = True

    # ---- data
    def batch_of(self, ids, train):
        xs, ys = [], []
        for i in ids:
            x = np.asarray(self.X[i], np.float32)
            if self.sar:
                x = x / 255.0
            y = np.asarray(self.Y[i], np.int64)
            if train:
                m = self.meta[i]
                top = random.randint(0, max(0, m["h"] - CROP))
                left = random.randint(0, max(0, m["w"] - CROP))
                x, y = x[:, top: top + CROP, left: left + CROP], y[top: top + CROP, left: left + CROP]
                if random.random() < 0.5:
                    x, y = x[:, :, ::-1], y[:, ::-1]
                turns = random.randint(0, 3)
                x, y = np.rot90(x, turns, (1, 2)), np.rot90(y, turns)
            xs.append(np.ascontiguousarray(x))
            ys.append(np.ascontiguousarray(y))
        return self.torch.from_numpy(np.stack(xs)), self.torch.from_numpy(np.stack(ys))

    def loader(self, ids, batch, workers=3):
        """Background threads fill batches from the memory-mapped arrays, so the GPU does not wait on disk."""
        import queue
        import threading

        weights = []
        for i in ids:
            y = np.asarray(self.Y[i])
            w = 1.0
            if self.sar:
                w = 2.0 if (y == 1).any() else 1.0
            else:
                w += 3.0 * (y == DEBRIS).any() + 2.0 * (y == OIL).any() + 1.0 * (y == VEG).any()
            weights.append(w)
        weights = np.array(weights) / np.sum(weights)
        order = np.random.choice(ids, size=len(ids), p=weights)
        chunks = [order[k: k + batch] for k in range(0, len(order) - batch + 1, batch)] or [order]
        out = queue.Queue(maxsize=8)
        todo = queue.Queue()
        for chunk in chunks:
            todo.put(chunk)

        def work():
            while True:
                try:
                    chunk = todo.get_nowait()
                except queue.Empty:
                    out.put(None)
                    return
                out.put(self.batch_of(chunk, True))

        for _ in range(workers):
            threading.Thread(target=work, daemon=True).start()
        finished = 0
        while finished < workers:
            item = out.get()
            if item is None:
                finished += 1
            else:
                yield item

    # ---- prediction: four 224 px windows over each 256 px patch, averaged
    def predict(self, net, images, chunk=8):
        torch = self.torch
        probs = []
        net.eval()
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16, enabled=self.device.type == "cuda"):
            for k in range(0, len(images), chunk):
                x = torch.as_tensor(np.stack(images[k: k + chunk]), dtype=torch.float32, device=self.device)
                acc = None
                count = torch.zeros(1, 1, PATCH, PATCH, device=self.device)
                for top, left in WINDOWS:
                    logits = net(x[:, :, top: top + CROP, left: left + CROP]).float()
                    p = torch.sigmoid(logits) if logits.shape[1] == 1 else torch.softmax(logits, 1)
                    if acc is None:
                        acc = torch.zeros(x.shape[0], p.shape[1], PATCH, PATCH, device=self.device)
                    acc[:, :, top: top + CROP, left: left + CROP] += p
                    count[:, :, top: top + CROP, left: left + CROP] += 1
                probs.append((acc / count).cpu().numpy().astype(np.float16))
        return np.concatenate(probs)

    def predict_ids(self, net, ids):
        """Returns flattened labels and per-pixel probabilities for the labelled pixels of these patches."""
        ys, ps = [], []
        for k in range(0, len(ids), 64):
            part = ids[k: k + 64]
            images = [np.asarray(self.X[i], np.float32) / (255.0 if self.sar else 1.0) for i in part]
            prob = self.predict(net, images)
            for j, i in enumerate(part):
                y = np.asarray(self.Y[i])
                keep = y >= 0
                ys.append(y[keep])
                ps.append(prob[j][:, keep].T)
        return np.concatenate(ys), np.concatenate(ps).astype(np.float32)

    def score(self, y, p, threshold=None):
        if self.spec["task"] == "multi":
            m = segmentation_metrics(y, p.argmax(1), p[:, DEBRIS])
            return m, 0.5 * m["debris"]["f1"] + 0.5 * m["macro_f1"]
        if self.sar:
            s = binary_scores(y == 1, p[:, 0] >= (threshold or 0.5))
            return {"oil": s}, s["iou"]
        m = debris_only_metrics(y, p[:, 0] >= (threshold or 0.5), p[:, 0])
        return m, m["debris"]["f1"]

    # ---- training
    def train(self, net):
        torch = self.torch
        spec = self.spec
        datasets = TRAIN_ON[spec["train_on"]]
        train_ids = indices_of(self.meta, "train", datasets)
        val_ids = indices_of(self.meta, "val", datasets)
        params = [p for p in net.parameters() if p.requires_grad]
        opt = torch.optim.AdamW(params, lr=spec["lr"], weight_decay=1e-4)
        scaler = torch.amp.GradScaler("cuda", enabled=self.device.type == "cuda")
        if spec["task"] == "multi":
            freq = np.maximum(self.freq, 1)
            share = freq / freq.sum()
            weight = np.clip((1 / share) ** 0.5, 0, None)
            weight = np.clip(weight / weight.mean(), 0.1, 10.0)
            weight[self.freq == 0] = 0.0
            ce = torch.nn.CrossEntropyLoss(weight=torch.tensor(weight, dtype=torch.float32, device=self.device),
                                           ignore_index=-1)
            loss_fn = lambda logits, y: ce(logits, y)
        else:
            target = 1 if self.sar else DEBRIS
            ys = np.concatenate([np.asarray(self.Y[i]).ravel()[::17] for i in train_ids[:2000]])
            ys = ys[ys >= 0]
            pos = max(1, int((ys == target).sum()))
            pos_weight = float(np.clip(math.sqrt((len(ys) - pos) / pos), 1, 20))
            bce = torch.nn.BCEWithLogitsLoss(reduction="none", pos_weight=torch.tensor(pos_weight, device=self.device))

            def loss_fn(logits, y):
                keep = (y >= 0).float()
                loss = bce(logits[:, 0], (y == target).float())
                return (loss * keep).sum() / keep.sum().clamp(min=1)

        state = {"epoch": 0, "elapsed": 0.0, "best": -1.0, "history": []}
        last = self.dir / "last.pt"
        if last.exists():
            ckpt = torch.load(last, map_location="cpu", weights_only=False)
            net.load_state_dict(ckpt["model"])
            opt.load_state_dict(ckpt["opt"])
            state = ckpt["state"]
            log(f"{self.name}: resumed at epoch {state['epoch']} ({state['elapsed'] / 3600:.2f} h done)")
        budget = spec["hours"] * 3600
        session_start = time.time()
        stop_at = min(self.deadline - CONFIG["eval_grace_h"] * 3600, session_start + budget - state["elapsed"])
        net.to(self.device)
        epoch_seconds = None
        while time.time() < stop_at:
            if epoch_seconds and time.time() + epoch_seconds > stop_at + 0.25 * epoch_seconds:
                break
            began = time.time()
            net.train()
            losses = []
            for x, y in self.loader(train_ids, spec["batch"]):
                elapsed = state["elapsed"] + (time.time() - session_start)
                frac = min(1.0, elapsed / max(budget, 1))
                lr = spec["lr"] * (frac / 0.03 if frac < 0.03 else 0.5 * (1 + math.cos(math.pi * frac)))
                for group in opt.param_groups:
                    group["lr"] = max(lr, spec["lr"] * 0.01)
                x, y = x.to(self.device, non_blocking=True), y.to(self.device, non_blocking=True)
                with torch.autocast("cuda", dtype=torch.float16, enabled=self.device.type == "cuda"):
                    logits = net(x)
                loss = loss_fn(logits.float(), y)
                opt.zero_grad(set_to_none=True)
                scaler.scale(loss).backward()
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(params, 1.0)
                scaler.step(opt)
                scaler.update()
                losses.append(float(loss.detach()))
                if time.time() > stop_at + 600:
                    break
            yv, pv = self.predict_ids(net, val_ids)
            _, score = self.score(yv, pv)
            state["epoch"] += 1
            state["elapsed"] += time.time() - began
            session_start = time.time()
            state["history"].append({"epoch": state["epoch"], "loss": float(np.mean(losses)) if losses else None,
                                     "val_score": score, "minutes": (time.time() - began) / 60})
            if score > state["best"]:
                state["best"] = score
                torch.save(net.state_dict(), self.dir / "best.pt")
            torch.save({"model": net.state_dict(), "opt": opt.state_dict(), "state": state}, last)
            epoch_seconds = time.time() - began
            log(f"{self.name}: epoch {state['epoch']} loss {np.mean(losses):.4f} val {score:.4f} "
                f"best {state['best']:.4f} ({epoch_seconds / 60:.1f} min)")
        return state

    # ---- whole job
    def run(self):
        torch = self.torch
        spec = self.spec
        log(f"{self.name}: starting on {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'}")
        net = build_network(spec, self.stats)
        state = {"epoch": 0, "history": []}
        if spec["hours"] > 0 and not (self.dir / "done.json").exists():
            state = self.train(net)
        if (self.dir / "best.pt").exists():
            net.load_state_dict(torch.load(self.dir / "best.pt", map_location="cpu"))
        net.to(self.device)

        result = {"model": self.name, "arch": spec["arch"], "task": spec["task"], "train_on": spec["train_on"],
                  "epochs": state.get("epoch", 0), "history": state.get("history", []),
                  "params_m": sum(p.numel() for p in net.parameters()) / 1e6}
        threshold = None
        if spec["task"] != "multi":
            if spec["arch"] == "mdd_unetpp" and spec["hours"] == 0:
                threshold = getattr(net, "published_threshold", 0.5)
                result["threshold_source"] = "published"
            else:
                datasets = TRAIN_ON[spec["train_on"]]
                yv, pv = self.predict_ids(net, indices_of(self.meta, "val", datasets))
                target = 1 if self.sar else DEBRIS
                threshold = best_threshold(yv == target, pv[:, 0])
                result["threshold_source"] = "tuned on val"
            result["threshold"] = threshold

        result["tests"] = {}
        test_sets = {"sos_test": ("sos",)} if self.sar else TEST_SETS
        for test, datasets in test_sets.items():
            y, p = self.predict_ids(net, indices_of(self.meta, "test", datasets))
            result["tests"][test], _ = self.score(y, p, threshold)
            del y, p
            gc.collect()

        if not self.sar:
            result["bangladesh"] = {}
            for path in sorted((TMP / "bd").glob("*.npz")):
                data = np.load(path)
                prob = self.predict(net, [data["x"]])[0].astype(np.float32)
                if prob.shape[0] == 1:
                    classes = np.where(prob[0] >= threshold, DEBRIS, WATER).astype(np.int8)
                else:
                    classes = prob.argmax(0).astype(np.int8)
                np.save(self.dir / f"bd_{path.stem}.npy", classes)
                result["bangladesh"][path.stem] = bangladesh_stats(classes, data["scl"], prob.shape[0] == 1)

        weights = MODELS / f"{self.name}.pt"
        torch.save(net.state_dict(), weights)
        result["size_mb"] = weights.stat().st_size / 1e6
        write_json(RESULTS / f"{self.name}.json", result)
        write_json(self.dir / "done.json", {"finished_at": time.time()})
        log(f"{self.name}: done, " + json.dumps({k: (v.get("debris", v.get("oil", {})).get("f1")) for k, v in result["tests"].items()}))


def bench_job(name, spec, iters):
    """CPU latency for one 224x224 tile with PyTorch and, where export works, ONNX Runtime."""
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    if spec.get("venv"):
        for site in glob.glob(str(VENV / "lib" / "python*" / "site-packages")):
            sys.path.insert(0, site)
    try:
        import torch

        torch.set_num_threads(4)
        sar = spec["task"] == "oil_sar"
        info = json.loads((TMP / ("sar_meta.json" if sar else "meta.json")).read_text())
        net = build_network(spec, info["stats"])
        net.load_state_dict(torch.load(MODELS / f"{name}.pt", map_location="cpu"))
        net.eval()
        x = torch.rand(1, 1 if sar else 11, CROP, CROP) * (1.0 if sar else 0.1)
        out = {}
        with torch.no_grad():
            for _ in range(2):
                net(x)
            times = []
            for _ in range(iters):
                t = time.time()
                net(x)
                times.append(time.time() - t)
        out["torch_cpu_ms"] = float(np.median(times) * 1000)
        try:
            import onnxruntime as ort

            path = MODELS / f"{name}.onnx"
            try:
                torch.onnx.export(net, x, str(path), opset_version=17, input_names=["x"], output_names=["logits"],
                                  dynamo=False)
            except TypeError:  # torch without the dynamo argument
                torch.onnx.export(net, x, str(path), opset_version=17, input_names=["x"], output_names=["logits"])
            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
            feed = {"x": x.numpy()}
            for _ in range(2):
                session.run(None, feed)
            times = []
            for _ in range(iters):
                t = time.time()
                session.run(None, feed)
                times.append(time.time() - t)
            out["onnx_cpu_ms"] = float(np.median(times) * 1000)
            out["onnx_mb"] = path.stat().st_size / 1e6
        except Exception as error:
            out["onnx_error"] = str(error)[:300]
        write_json(RUNS / name / "bench.json", out)
        log(f"{name}: CPU {out}")
    except Exception:
        log(f"{name}: benchmark failed\n{traceback.format_exc()}")


# --------------------------------------------------------------------------------------------------------------
# 5. MariNeXt (Kikaki et al. 2024): SegNeXt MSCAN-tiny encoder + LightHam decoder, ported from mmseg to PyTorch
# --------------------------------------------------------------------------------------------------------------

def _marinext_classes():
    import torch
    from torch import nn
    import torch.nn.functional as F

    class DropPath(nn.Module):
        def __init__(self, p):
            super().__init__()
            self.p = p

        def forward(self, x):
            if not self.training or self.p == 0:
                return x
            keep = 1 - self.p
            mask = x.new_empty(x.shape[0], *([1] * (x.ndim - 1))).bernoulli_(keep)
            return x * mask / keep

    class StemConv(nn.Module):
        def __init__(self, cin, cout):
            super().__init__()
            self.proj = nn.Sequential(nn.Conv2d(cin, cout // 2, 3, 2, 1), nn.BatchNorm2d(cout // 2), nn.GELU(),
                                      nn.Conv2d(cout // 2, cout, 3, 2, 1), nn.BatchNorm2d(cout))

        def forward(self, x):
            return self.proj(x)

    class PatchEmbed(nn.Module):
        def __init__(self, cin, cout):
            super().__init__()
            self.proj = nn.Conv2d(cin, cout, 3, 2, 1)
            self.norm = nn.BatchNorm2d(cout)

        def forward(self, x):
            return self.norm(self.proj(x))

    class AttentionModule(nn.Module):
        def __init__(self, d):
            super().__init__()
            self.conv0 = nn.Conv2d(d, d, 5, padding=2, groups=d)
            self.conv0_1 = nn.Conv2d(d, d, (1, 7), padding=(0, 3), groups=d)
            self.conv0_2 = nn.Conv2d(d, d, (7, 1), padding=(3, 0), groups=d)
            self.conv1_1 = nn.Conv2d(d, d, (1, 11), padding=(0, 5), groups=d)
            self.conv1_2 = nn.Conv2d(d, d, (11, 1), padding=(5, 0), groups=d)
            self.conv2_1 = nn.Conv2d(d, d, (1, 21), padding=(0, 10), groups=d)
            self.conv2_2 = nn.Conv2d(d, d, (21, 1), padding=(10, 0), groups=d)
            self.conv3 = nn.Conv2d(d, d, 1)

        def forward(self, x):
            attn = self.conv0(x)
            attn = attn + self.conv0_2(self.conv0_1(attn)) + self.conv1_2(self.conv1_1(attn)) + self.conv2_2(self.conv2_1(attn))
            return self.conv3(attn) * x

    class SpatialAttention(nn.Module):
        def __init__(self, d):
            super().__init__()
            self.proj_1 = nn.Conv2d(d, d, 1)
            self.activation = nn.GELU()
            self.spatial_gating_unit = AttentionModule(d)
            self.proj_2 = nn.Conv2d(d, d, 1)

        def forward(self, x):
            return self.proj_2(self.spatial_gating_unit(self.activation(self.proj_1(x)))) + x

    class Mlp(nn.Module):
        def __init__(self, d, hidden):
            super().__init__()
            self.fc1 = nn.Conv2d(d, hidden, 1)
            self.dwconv = nn.Conv2d(hidden, hidden, 3, 1, 1, groups=hidden)
            self.act = nn.GELU()
            self.fc2 = nn.Conv2d(hidden, d, 1)

        def forward(self, x):
            return self.fc2(self.act(self.dwconv(self.fc1(x))))

    class Block(nn.Module):
        def __init__(self, d, ratio, drop_path):
            super().__init__()
            self.norm1 = nn.BatchNorm2d(d)
            self.attn = SpatialAttention(d)
            self.drop_path = DropPath(drop_path)
            self.norm2 = nn.BatchNorm2d(d)
            self.mlp = Mlp(d, int(d * ratio))
            self.layer_scale_1 = nn.Parameter(1e-2 * torch.ones(d))
            self.layer_scale_2 = nn.Parameter(1e-2 * torch.ones(d))

        def forward(self, x):
            x = x + self.drop_path(self.layer_scale_1.view(1, -1, 1, 1) * self.attn(self.norm1(x)))
            return x + self.drop_path(self.layer_scale_2.view(1, -1, 1, 1) * self.mlp(self.norm2(x)))

    class MSCAN(nn.Module):
        def __init__(self, cin, dims=(32, 64, 160, 256), ratios=(8, 8, 4, 4), depths=(3, 3, 5, 2), drop_path=0.1):
            super().__init__()
            rates = torch.linspace(0, drop_path, sum(depths)).tolist()
            k = 0
            self.embeds, self.stages, self.norms = nn.ModuleList(), nn.ModuleList(), nn.ModuleList()
            for i in range(4):
                self.embeds.append(StemConv(cin, dims[0]) if i == 0 else PatchEmbed(dims[i - 1], dims[i]))
                self.stages.append(nn.ModuleList([Block(dims[i], ratios[i], rates[k + j]) for j in range(depths[i])]))
                self.norms.append(nn.LayerNorm(dims[i]))
                k += depths[i]

        def forward(self, x):
            outs = []
            for embed, blocks, norm in zip(self.embeds, self.stages, self.norms):
                x = embed(x)
                for block in blocks:
                    x = block(x)
                x = norm(x.permute(0, 2, 3, 1)).permute(0, 3, 1, 2).contiguous()
                outs.append(x)
            return outs

    class NMF2D(nn.Module):
        """Non-negative matrix factorisation as a global context module (Hamburger, Geng et al. 2021)."""

        def __init__(self, rank=16, train_steps=6, eval_steps=7):
            super().__init__()
            self.rank, self.train_steps, self.eval_steps = rank, train_steps, eval_steps

        @staticmethod
        def _step(x, bases, coef):
            coef = coef * torch.bmm(x.transpose(1, 2), bases) / (coef.bmm(bases.transpose(1, 2).bmm(bases)) + 1e-6)
            bases = bases * torch.bmm(x, coef) / (bases.bmm(coef.transpose(1, 2).bmm(coef)) + 1e-6)
            return bases, coef

        def forward(self, x):
            b, c, h, w = x.shape
            x = x.view(b, c, h * w)
            bases = F.normalize(torch.rand(b, c, self.rank, device=x.device, dtype=x.dtype), dim=1)
            with torch.no_grad():
                coef = F.softmax(torch.bmm(x.transpose(1, 2), bases), dim=-1)
                for _ in range(self.train_steps if self.training else self.eval_steps):
                    bases, coef = self._step(x, bases, coef)
            coef = coef * torch.bmm(x.transpose(1, 2), bases) / (coef.bmm(bases.transpose(1, 2).bmm(bases)) + 1e-6)
            return torch.bmm(bases, coef.transpose(1, 2)).view(b, c, h, w)

    class LightHamHead(nn.Module):
        def __init__(self, in_channels=(32, 64, 160, 256), ham=256, channels=256, classes=K):
            super().__init__()
            self.squeeze = nn.Sequential(nn.Conv2d(sum(in_channels), ham, 1, bias=False), nn.GroupNorm(32, ham), nn.ReLU(True))
            self.ham_in = nn.Conv2d(ham, ham, 1)
            self.ham = NMF2D()
            self.ham_out = nn.Sequential(nn.Conv2d(ham, ham, 1, bias=False), nn.GroupNorm(32, ham))
            self.align = nn.Sequential(nn.Conv2d(ham, channels, 1, bias=False), nn.GroupNorm(32, channels), nn.ReLU(True))
            self.cls = nn.Sequential(nn.Dropout2d(0.1), nn.Conv2d(channels, classes, 1))

        def forward(self, feats):
            size = feats[0].shape[2:]
            x = torch.cat([F.interpolate(f, size=size, mode="bilinear", align_corners=False) for f in feats], 1)
            x = self.squeeze(x)
            with torch.autocast("cuda", enabled=False):
                x = x.float()
                enjoy = self.ham(F.relu(self.ham_in(x)))
                x = F.relu(x + self.ham_out(enjoy))
            return self.cls(self.align(x))

    class Model(nn.Module):
        def __init__(self, cin, classes):
            super().__init__()
            self.backbone = MSCAN(cin)
            self.decode_head = LightHamHead(classes=classes)

        def forward(self, x):
            return self.decode_head(self.backbone(x))

    return Model


def MariNeXt(cin, classes):
    return _marinext_classes()(cin, classes)


# --------------------------------------------------------------------------------------------------------------
# 6. Scheduling, report
# --------------------------------------------------------------------------------------------------------------

def restore_previous():
    for done in INPUT.rglob("runs/*/last.pt"):
        name = done.parent.name
        if name in JOBS and not (RUNS / name).exists():
            shutil.copytree(done.parent, RUNS / name)
            log(f"{name}: restored earlier run from {done.parent}")
    for done in INPUT.rglob("runs/*/done.json"):
        name = done.parent.name
        if name in JOBS and not (RUNS / name / "done.json").exists():
            shutil.copytree(done.parent, RUNS / name, dirs_exist_ok=True)
            for result in done.parents[2].rglob(f"results/{name}.json"):
                shutil.copy(result, RESULTS / result.name)
            for weights in done.parents[2].rglob(f"models/{name}.pt"):
                shutil.copy(weights, MODELS / weights.name)
            log(f"{name}: restored finished run")


def schedule():
    ctx = mp.get_context("fork")
    if "torch" in sys.modules:
        log("warning: torch was imported in the main process before forking")
    pending = [n for n in JOBS if not ((RUNS / n / "done.json").exists() and (RESULTS / f"{n}.json").exists())]
    gpus = list(range(gpu_count()))
    log(f"jobs: {pending} on {len(gpus)} GPU(s)")
    running = {}
    while pending or running:
        for gpu in gpus:
            if gpu in running or not pending:
                continue
            remaining_h = hours_left() - CONFIG["reserve_h"]
            name = pending.pop(0)
            spec = dict(JOBS[name])
            if remaining_h < CONFIG["eval_grace_h"] + 0.05:
                log(f"{name}: skipped, out of time")
                write_json(RESULTS / f"{name}.json", {"model": name, "error": "skipped: run out of time"})
                continue
            spec["hours"] = min(spec["hours"], max(0.0, remaining_h - CONFIG["eval_grace_h"]))
            deadline = time.time() + (spec["hours"] + CONFIG["eval_grace_h"]) * 3600
            process = ctx.Process(target=run_job, args=(name, spec, gpu, deadline))
            process.start()
            running[gpu] = (name, process, deadline + 0.5 * 3600)
            log(f"{name}: started on GPU {gpu}, {spec['hours']:.2f} h training budget")
        time.sleep(20)
        for gpu, (name, process, hard) in list(running.items()):
            if not process.is_alive():
                process.join()
                del running[gpu]
                log(f"{name}: process ended (exit {process.exitcode})")
            elif time.time() > hard:
                process.terminate()
                process.join(30)
                del running[gpu]
                log(f"{name}: killed after passing its hard deadline")
                if not (RESULTS / f"{name}.json").exists():
                    write_json(RESULTS / f"{name}.json", {"model": name, "error": "killed at hard deadline"})


def benchmarks():
    ctx = mp.get_context("fork")
    for name, spec in JOBS.items():
        if (RUNS / name / "bench.json").exists() or not (MODELS / f"{name}.pt").exists():
            continue
        if hours_left() < 0.15:
            log("benchmarks: out of time")
            break
        process = ctx.Process(target=bench_job, args=(name, spec, CONFIG["bench_iters"]))
        process.start()
        process.join(1200)
        if process.is_alive():
            process.terminate()


def fmt(value, digits=3):
    return "–" if value is None else (f"{value:.{digits}f}" if isinstance(value, float) else str(value))


def bangladesh_figure(results):
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import ListedColormap
    except Exception:
        return
    colours = ListedColormap(["#e11d48", "#16a34a", "#a855f7", "#1e3a8a", "#d4d4d4"])
    models = [r["model"] for r in results if r.get("bangladesh")]
    sites = sorted((TMP / "bd").glob("*.npz"))
    if not models or not sites:
        return
    fig, axes = plt.subplots(len(sites), len(models) + 1, figsize=(2.2 * (len(models) + 1), 2.3 * len(sites)), squeeze=False)
    for row, path in enumerate(sites):
        data = np.load(path)
        info = json.loads(str(data["meta"]))
        rgb = np.clip(np.stack([data["x"][3], data["x"][2], data["x"][1]], -1) * 3.5, 0, 1)
        axes[row, 0].imshow(rgb)
        axes[row, 0].set_title(f"{info['label'][:26]}\n{info['date']}", fontsize=7)
        for col, name in enumerate(models, 1):
            classes_path = RUNS / name / f"bd_{path.stem}.npy"
            if classes_path.exists():
                axes[row, col].imshow(rgb)
                classes = np.load(classes_path).astype(float)
                shown = np.ma.masked_where(np.isin(classes, [WATER, 4]), classes)
                axes[row, col].imshow(shown, cmap=colours, vmin=0, vmax=4, alpha=0.8, interpolation="nearest")
            if row == 0:
                axes[row, col].set_title(name, fontsize=7)
    for ax in axes.ravel():
        ax.axis("off")
    fig.suptitle("Bangladesh dry-season Sentinel-2 (2.56 km crops). Red debris, green floating vegetation, purple oil",
                 fontsize=9)
    fig.tight_layout()
    fig.savefig(RESULTS / f"bangladesh_preview_part_{PART}.png", dpi=110)
    plt.close(fig)


def report():
    results = []
    for name in (["fdi_threshold", "random_forest"] if PART == "a" else []) + list(JOBS):
        path = RESULTS / f"{name}.json"
        if path.exists():
            r = json.loads(path.read_text())
            bench = RUNS / name / "bench.json"
            if bench.exists():
                r["bench"] = json.loads(bench.read_text())
            results.append(r)
    data = json.loads((RESULTS / "data.json").read_text()) if (RESULTS / "data.json").exists() else {}
    lines = [f"# TerraLink satellite waste detection, part {PART.upper()} ({MODE})", "",
             f"Run time {(time.time() - START) / 3600:.2f} h. Classes: {', '.join(CLASSES)}.", ""]
    if data:
        lines += [f"Patches: {data.get('counts')}. Train/val patches dropped for overlapping the other dataset's test "
                  f"split: {data.get('leakage_dropped')} (georeferenced patches: {data.get('georeferenced')}).", ""]
    lines += ["## Debris (debris against everything else, labelled pixels)", "",
              "| Model | Test set | Precision | Recall | F1 | IoU | AP | Water flagged as debris |", "|---|---|---|---|---|---|---|---|"]
    for r in results:
        for test, m in (r.get("tests") or {}).items():
            if "debris" not in m:
                continue
            d = m["debris"]
            lines.append(f"| {r['model']} | {test} | {fmt(d['precision'])} | {fmt(d['recall'])} | {fmt(d['f1'])} | "
                         f"{fmt(d['iou'])} | {fmt(d.get('ap'))} | {fmt(m.get('water_flagged_as_debris'), 4)} |")
    lines += ["", "## All classes (all_test unless noted)", "",
              "| Model | Macro F1 | Debris F1 | Vegetation F1 | Oil F1 | Water F1 | Other F1 |", "|---|---|---|---|---|---|---|"]
    for r in results:
        for test in ("all_test", "marida_test", "mados_test"):
            m = (r.get("tests") or {}).get(test)
            if m and "per_class" in m:
                pc = m["per_class"]
                label = r["model"] if test == "all_test" else f"{r['model']} ({test})"
                lines.append(f"| {label} | {fmt(m['macro_f1'])} | " + " | ".join(fmt(pc[c]['f1']) for c in CLASSES) + " |")
    sar = [r for r in results if "sos_test" in (r.get("tests") or {})]
    if sar:
        lines += ["", "## Sentinel-1 oil slicks (SOS dataset, Sentinel-1 part)", "",
                  "| Model | Precision | Recall | F1 | IoU |", "|---|---|---|---|---|"]
        for r in sar:
            o = r["tests"]["sos_test"]["oil"]
            lines.append(f"| {r['model']} | {fmt(o['precision'])} | {fmt(o['recall'])} | {fmt(o['f1'])} | {fmt(o['iou'])} |")
    lines += ["", "## Size and CPU speed (one 224x224 tile, 4 threads)", "",
              "| Model | Params (M) | Weights (MB) | Epochs | PyTorch CPU ms | ONNX CPU ms |", "|---|---|---|---|---|---|"]
    for r in results:
        b = r.get("bench", {})
        lines.append(f"| {r['model']} | {fmt(r.get('params_m'), 1)} | {fmt(r.get('size_mb'), 1)} | {r.get('epochs', '–')} | "
                     f"{fmt(b.get('torch_cpu_ms', r.get('cpu_ms')), 1)} | {fmt(b.get('onnx_cpu_ms'), 1)} |")
    lines += ["", "## Bangladesh preview (no labels: share of SCL water pixels each model flags)", "",
              "| Model | Site | Debris | Vegetation | Oil |", "|---|---|---|---|---|"]
    for r in results:
        for site, s in (r.get("bangladesh") or {}).items():
            lines.append(f"| {r['model']} | {site} | {fmt(s.get('debris_share_of_water'), 4)} | "
                         f"{fmt(s.get('floating_vegetation_share_of_water'), 4)} | {fmt(s.get('oil_share_of_water'), 4)} |")
    errors = [r for r in results if r.get("error")]
    if errors:
        lines += ["", "## Failed or skipped", ""] + [f"- {r['model']}: {r['error'].strip().splitlines()[-1][:300]}" for r in errors]
    lines += ["", "## Caveats", "",
              "- MARIDA and MADOS are sea scenes (ACOLITE Rayleigh-corrected reflectance). Bangladesh crops are Sen2Cor "
              "L2A reflectance from Earth Search, so the preview has a processing and a domain gap; treat it as a visual check.",
              "- Debris is under 1% of labelled pixels, so look at debris F1, AP and the water false-alarm rate, not accuracy.",
              "- marinedebrisdetector expects Sentinel-2 band B9, which MARIDA and MADOS lack; B8A stands in for it.",
              "- Floating vegetation (Sargassum, algae, organic matter) stands in for water hyacinth, which has no open labels.",
              "- The SOS oil set's licence is not stated on Kaggle; check it before using that model outside research."]
    (RESULTS / "report.md").write_text("\n".join(lines) + "\n")
    write_json(RESULTS / "results.json", results)
    bangladesh_figure(results)
    log("report written")


def main():
    log(f"TerraLink satellite pipeline, part {PART}, mode {MODE}")
    install()
    restore_previous()
    info = prepare_optical()
    if PART == "b":
        try:
            prepare_sar()
        except Exception:
            log(f"SOS preparation failed\n{traceback.format_exc()}")
            JOBS.pop("sar_oil_unet_r34", None)
            write_json(RESULTS / "sar_oil_unet_r34.json", {"model": "sar_oil_unet_r34", "error": traceback.format_exc()[-2000:]})
    try:
        prepare_bangladesh()
    except Exception:
        log(f"Bangladesh scenes failed\n{traceback.format_exc()}")
    if PART == "a":
        try:
            run_baselines(info)
        except Exception:
            log(f"baselines failed\n{traceback.format_exc()}")
    report()
    schedule()
    report()
    benchmarks()
    report()
    sh("du -sh /kaggle/working/*")


if __name__ == "__main__":
    main()
