#!/usr/bin/env bash
# Pushes one part of the satellite pipeline to Kaggle as a private script notebook and starts it on T4 GPUs.
#   ./push.sh a smoke            part A (baselines, CNNs) on a tiny slice, about 20-30 minutes
#   ./push.sh b full             part B (foundation models, radar) for real
#   ./push.sh a full --resume    also attaches that notebook's previous output, so finished models are
#                                skipped and unfinished ones continue from last.pt
# The two parts are meant to run at the same time, usually on two Kaggle accounts.
# Needs KAGGLE_USERNAME and KAGGLE_KEY (or KAGGLE_API_TOKEN) for the account to run on, and the kaggle CLI.
set -euo pipefail

PART="${1:?usage: push.sh a|b smoke|full [--resume]}"
MODE="${2:?usage: push.sh a|b smoke|full [--resume]}"
RESUME="${3:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
USER_NAME="${KAGGLE_USERNAME:?set KAGGLE_USERNAME}"
case "$PART" in a|b) ;; *) echo "part must be a or b" >&2; exit 1 ;; esac
case "$MODE" in smoke|full) ;; *) echo "mode must be smoke or full" >&2; exit 1 ;; esac

UPPER="$(echo "$PART" | tr a-z A-Z)"
SLUG="terralink-satellite-waste-$PART"
TITLE="TerraLink Satellite Waste $UPPER"
if [ "$MODE" = "smoke" ]; then SLUG="$SLUG-smoke"; TITLE="$TITLE Smoke"; fi

OUT="$HERE/.build/$PART-$MODE"
rm -rf "$OUT" && mkdir -p "$OUT"
sed -e "s/^MODE = \"full\"$/MODE = \"$MODE\"/" -e "s/^PART = \"a\"$/PART = \"$PART\"/" \
  "$HERE/terralink_satellite_pipeline.py" > "$OUT/terralink_satellite_pipeline.py"
grep -q "^MODE = \"$MODE\"$" "$OUT/terralink_satellite_pipeline.py"
grep -q "^PART = \"$PART\"$" "$OUT/terralink_satellite_pipeline.py"

DATASETS="[]"
if [ "$PART" = "b" ]; then DATASETS='["bitsandlayers/sar-oil-spill-segmentation-dataset-sos"]'; fi
KERNEL_SOURCES="[]"
if [ "$RESUME" = "--resume" ]; then KERNEL_SOURCES="[\"$USER_NAME/$SLUG\"]"; fi

cat > "$OUT/kernel-metadata.json" <<JSON
{
  "id": "$USER_NAME/$SLUG",
  "title": "$TITLE",
  "code_file": "terralink_satellite_pipeline.py",
  "language": "python",
  "kernel_type": "script",
  "is_private": true,
  "enable_gpu": true,
  "enable_tpu": false,
  "enable_internet": true,
  "dataset_sources": $DATASETS,
  "competition_sources": [],
  "kernel_sources": $KERNEL_SOURCES,
  "model_sources": []
}
JSON

kaggle kernels push -p "$OUT" --accelerator NvidiaTeslaT4
echo "https://www.kaggle.com/code/$USER_NAME/$SLUG"
