#!/usr/bin/env bash
# Pushes the pipeline to Kaggle as a private script notebook and starts a run on a T4 GPU.
#   ./push.sh smoke            every stage on a tiny slice, a few minutes
#   ./push.sh full             the real run, about 11 hours
#   ./push.sh full --resume    also attaches the previous full run's output, so finished models are
#                              skipped and unfinished ones continue from their last checkpoint
# Needs KAGGLE_USERNAME and KAGGLE_KEY (or KAGGLE_API_TOKEN) in the environment, and the kaggle CLI.
set -euo pipefail

MODE="${1:?usage: push.sh smoke|full [--resume]}"
RESUME="${2:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
USER_NAME="${KAGGLE_USERNAME:?set KAGGLE_USERNAME}"

if [ "$MODE" = "smoke" ]; then
  TITLE="TerraLink Waste Detection Smoke"; SLUG="terralink-waste-detection-smoke"
else
  TITLE="TerraLink Waste Detection"; SLUG="terralink-waste-detection"
fi

OUT="$HERE/.build/$MODE"
rm -rf "$OUT" && mkdir -p "$OUT"
sed "s/^MODE = \"full\"$/MODE = \"$MODE\"/" "$HERE/terralink_waste_pipeline.py" > "$OUT/terralink_waste_pipeline.py"
grep -q "^MODE = \"$MODE\"$" "$OUT/terralink_waste_pipeline.py"

KERNEL_SOURCES="[]"
if [ "$RESUME" = "--resume" ]; then KERNEL_SOURCES="[\"$USER_NAME/$SLUG\"]"; fi

cat > "$OUT/kernel-metadata.json" <<JSON
{
  "id": "$USER_NAME/$SLUG",
  "title": "$TITLE",
  "code_file": "terralink_waste_pipeline.py",
  "language": "python",
  "kernel_type": "script",
  "is_private": true,
  "enable_gpu": true,
  "enable_tpu": false,
  "enable_internet": true,
  "dataset_sources": [
    "vencerlanz09/taco-dataset-yolo-format",
    "kdas2004/riverrevive-floating-river-waste-detection",
    "zhiaun/river-floating-trash-datasets",
    "suhailsh7/water-trash-dataset",
    "puneet6060/intel-image-classification"
  ],
  "competition_sources": [],
  "kernel_sources": $KERNEL_SOURCES,
  "model_sources": []
}
JSON

kaggle kernels push -p "$OUT" --accelerator NvidiaTeslaT4
echo "https://www.kaggle.com/code/$USER_NAME/$SLUG"
