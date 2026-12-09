# Satellite waste model contract

What the backend sends to the satellite waste model and what comes back. The code form is
[`app/ml/satellite_waste_contract.py`](../app/ml/satellite_waste_contract.py), and
[`tests/test_satellite_waste_contract.py`](../tests/test_satellite_waste_contract.py) checks the real ONNX files against it.
The reasoning (why SegFormer-B0, how findings are made and shown) is in [BACKEND_PLAN.md](BACKEND_PLAN.md) §4c.

| | SegFormer-B0 (used) | U-Net ResNet-34 (fallback) |
|---|---|---|
| Weights | `satellite-waste/segformer_b0/segformer_b0.onnx` | `satellite-waste/unet_r34/unet_r34.onnx` |
| Input `x` | float32, 1 × 11 × 224 × 224, fixed shape | same |
| Output `logits` | float32, 1 × 5 × 224 × 224 | same |
| Speed on CPU | 28 ms per tile | 57 ms per tile |
| Macro F1 (MARIDA + MADOS test) | 0.893 | 0.863 |

**Bands, in order:** B1 B2 B3 B4 B5 B6 B7 B8 B8A B11 B12. In Earth Search these are the assets `coastal`, `blue`, `green`,
`red`, `rededge1`, `rededge2`, `rededge3`, `nir`, `nir08`, `swir16`, `swir22`, all at 10 m.

**Pixel values:** reflectance, `DN × 1e-4 + offset`. The offset is −0.1 only for scenes that are not harmonised. No-data
becomes 0 and values are clipped to −0.1 … 1.5. The model normalises inside, so do not normalise again.

**Classes, in output order:** `debris`, `floating_vegetation`, `oil`, `water`, `other`. Apply softmax over the class axis.

**Tiling:** windows of 224 px overlapping by 32 px; average the probabilities where they overlap.

**Masking:** keep pixels inside the lake outline. Drop SCL 3, 8, 9 and 10 (shadow, cloud, cirrus). Do not mask to SCL water.

**Findings:** `debris` and `floating_vegetation` use the highest-probability class; `oil` needs a mean probability of at
least 0.8 and is hidden by default. A group needs at least 3 touching pixels.

## Still open

- **Licence (B3).** The encoder starts from `nvidia/mit-b0`, released for non-commercial use. Someone has to confirm that
  TerraLink's NGO use qualifies. If not, U-Net ResNet-34 is the drop-in replacement and nothing else here changes.
- **Weights location.** Version `v1` is in the private Hugging Face repo once `ml/publish_models.py` has been run
  (B1). Until then `ml/fetch_models.py --from-local` copies them from the training checkout.
