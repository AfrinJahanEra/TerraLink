# TerraLink satellite waste detection, part B (full)

Run time 4.84 h. Classes: debris, floating_vegetation, oil, water, other.

Patches: {'marida_train': 694, 'marida_val': 328, 'marida_test': 359, 'mados_train': 1433, 'mados_val': 642, 'mados_test': 728}. Train/val patches dropped for overlapping the other dataset's test split: 0 (georeferenced patches: 4184).

## Debris (debris against everything else, labelled pixels)

| Model | Test set | Precision | Recall | F1 | IoU | AP | Water flagged as debris |
|---|---|---|---|---|---|---|---|
| prithvi_eo2_100m | marida_test | 0.496 | 0.724 | 0.589 | 0.418 | 0.621 | 0.0013 |
| prithvi_eo2_100m | mados_test | 0.242 | 0.620 | 0.348 | 0.211 | 0.369 | 0.0007 |
| prithvi_eo2_100m | all_test | 0.288 | 0.649 | 0.399 | 0.250 | 0.410 | 0.0009 |
| terramind_v1_base | marida_test | 0.386 | 0.751 | 0.510 | 0.342 | 0.556 | 0.0014 |
| terramind_v1_base | mados_test | 0.472 | 0.774 | 0.586 | 0.414 | 0.579 | 0.0005 |
| terramind_v1_base | all_test | 0.444 | 0.767 | 0.563 | 0.392 | 0.566 | 0.0009 |
| ssl4eo_resnet50 | marida_test | 0.458 | 0.932 | 0.614 | 0.443 | 0.591 | 0.0023 |
| ssl4eo_resnet50 | mados_test | 0.282 | 0.982 | 0.438 | 0.280 | 0.283 | 0.0046 |
| ssl4eo_resnet50 | all_test | 0.314 | 0.968 | 0.475 | 0.311 | 0.326 | 0.0038 |

## All classes (all_test unless noted)

| Model | Macro F1 | Debris F1 | Vegetation F1 | Oil F1 | Water F1 | Other F1 |
|---|---|---|---|---|---|---|
| prithvi_eo2_100m | 0.788 | 0.399 | 0.899 | 0.781 | 0.963 | 0.895 |
| prithvi_eo2_100m (marida_test) | 0.840 | 0.589 | 0.857 | 0.000 | 0.978 | 0.934 |
| prithvi_eo2_100m (mados_test) | 0.765 | 0.348 | 0.925 | 0.791 | 0.955 | 0.805 |
| terramind_v1_base | 0.807 | 0.563 | 0.931 | 0.827 | 0.943 | 0.769 |
| terramind_v1_base (marida_test) | 0.851 | 0.510 | 0.950 | 0.000 | 0.988 | 0.957 |
| terramind_v1_base (mados_test) | 0.751 | 0.586 | 0.922 | 0.830 | 0.917 | 0.501 |
| ssl4eo_resnet50 | 0.812 | 0.475 | 0.876 | 0.865 | 0.969 | 0.874 |
| ssl4eo_resnet50 (marida_test) | 0.842 | 0.614 | 0.862 | 0.000 | 0.977 | 0.916 |
| ssl4eo_resnet50 (mados_test) | 0.787 | 0.438 | 0.883 | 0.867 | 0.965 | 0.781 |

## Sentinel-1 oil slicks (SOS dataset, Sentinel-1 part)

| Model | Precision | Recall | F1 | IoU |
|---|---|---|---|---|
| sar_oil_unet_r34 | 0.866 | 0.915 | 0.890 | 0.802 |

## Size and CPU speed (one 224x224 tile, 4 threads)

| Model | Params (M) | Weights (MB) | Epochs | PyTorch CPU ms | ONNX CPU ms |
|---|---|---|---|---|---|
| prithvi_eo2_100m | 98.3 | 393.9 | 130 | 338.2 | – |
| terramind_v1_base | 99.2 | 397.5 | 110 | 323.5 | – |
| ssl4eo_resnet50 | 35.4 | 141.8 | 149 | 94.5 | – |
| sar_oil_unet_r34 | 24.4 | 97.9 | 173 | 89.7 | 56.5 |

## Bangladesh preview (no labels: share of SCL water pixels each model flags)

| Model | Site | Debris | Vegetation | Oil |
|---|---|---|---|---|
| prithvi_eo2_100m | buriganga_sadarghat | 0.0000 | 0.2664 | 0.0000 |
| prithvi_eo2_100m | coxs_bazar | 0.0012 | 0.0035 | 0.0000 |
| prithvi_eo2_100m | gulshan_lake | 0.0004 | 0.1982 | 0.0000 |
| prithvi_eo2_100m | karnaphuli_mouth | 0.0127 | 0.0057 | 0.0000 |
| prithvi_eo2_100m | meghna_chandpur | 0.0127 | 0.0021 | 0.0000 |
| prithvi_eo2_100m | padma_mawa | 0.0304 | 0.0179 | 0.0000 |
| prithvi_eo2_100m | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| prithvi_eo2_100m | tanguar_haor | 0.0326 | 0.0006 | 0.0000 |
| terramind_v1_base | buriganga_sadarghat | 0.0000 | 0.2463 | 0.1458 |
| terramind_v1_base | coxs_bazar | 0.0000 | 0.0002 | 0.0000 |
| terramind_v1_base | gulshan_lake | 0.0000 | 0.0824 | 0.0277 |
| terramind_v1_base | karnaphuli_mouth | 0.0000 | 0.0092 | 0.0000 |
| terramind_v1_base | meghna_chandpur | 0.0000 | 0.0171 | 0.0000 |
| terramind_v1_base | padma_mawa | 0.0000 | 0.0199 | 0.0000 |
| terramind_v1_base | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| terramind_v1_base | tanguar_haor | 0.0000 | 0.0005 | 0.0000 |
| ssl4eo_resnet50 | buriganga_sadarghat | 0.0000 | 0.7152 | 0.0000 |
| ssl4eo_resnet50 | coxs_bazar | 0.0000 | 0.0056 | 0.0000 |
| ssl4eo_resnet50 | gulshan_lake | 0.0000 | 0.4446 | 0.2720 |
| ssl4eo_resnet50 | karnaphuli_mouth | 0.0000 | 0.0353 | 0.0051 |
| ssl4eo_resnet50 | meghna_chandpur | 0.0000 | 0.1372 | 0.0000 |
| ssl4eo_resnet50 | padma_mawa | 0.0000 | 0.1225 | 0.0000 |
| ssl4eo_resnet50 | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| ssl4eo_resnet50 | tanguar_haor | 0.0000 | 0.0288 | 0.0003 |

## Caveats

- MARIDA and MADOS are sea scenes (ACOLITE Rayleigh-corrected reflectance). Bangladesh crops are Sen2Cor L2A reflectance from Earth Search, so the preview has a processing and a domain gap; treat it as a visual check.
- Debris is under 1% of labelled pixels, so look at debris F1, AP and the water false-alarm rate, not accuracy.
- marinedebrisdetector expects Sentinel-2 band B9, which MARIDA and MADOS lack; B8A stands in for it.
- Floating vegetation (Sargassum, algae, organic matter) stands in for water hyacinth, which has no open labels.
- The SOS oil set's licence is not stated on Kaggle; check it before using that model outside research.
