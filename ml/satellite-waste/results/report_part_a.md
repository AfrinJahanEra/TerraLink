# TerraLink satellite waste detection, part A (full)

Run time 3.94 h. Classes: debris, floating_vegetation, oil, water, other.

Patches: {'marida_train': 694, 'marida_val': 328, 'marida_test': 359, 'mados_train': 1433, 'mados_val': 642, 'mados_test': 728}. Train/val patches dropped for overlapping the other dataset's test split: 0 (georeferenced patches: 4184).

## Debris (debris against everything else, labelled pixels)

| Model | Test set | Precision | Recall | F1 | IoU | AP | Water flagged as debris |
|---|---|---|---|---|---|---|---|
| fdi_threshold | marida_test | 0.002 | 0.661 | 0.005 | 0.002 | 0.002 | 0.6178 |
| fdi_threshold | mados_test | 0.007 | 0.837 | 0.013 | 0.007 | 0.004 | 0.3581 |
| fdi_threshold | all_test | 0.005 | 0.787 | 0.009 | 0.005 | 0.003 | 0.4476 |
| random_forest | marida_test | 0.698 | 0.921 | 0.794 | 0.659 | 0.890 | 0.0001 |
| random_forest | mados_test | 0.501 | 0.841 | 0.628 | 0.457 | 0.741 | 0.0000 |
| random_forest | all_test | 0.547 | 0.863 | 0.670 | 0.504 | 0.777 | 0.0001 |
| unet_r34 | marida_test | 0.719 | 0.887 | 0.794 | 0.659 | 0.859 | 0.0003 |
| unet_r34 | mados_test | 0.426 | 0.876 | 0.574 | 0.402 | 0.535 | 0.0002 |
| unet_r34 | all_test | 0.482 | 0.879 | 0.623 | 0.452 | 0.567 | 0.0002 |
| segformer_b0 | marida_test | 0.686 | 0.871 | 0.768 | 0.623 | 0.795 | 0.0005 |
| segformer_b0 | mados_test | 0.576 | 0.866 | 0.692 | 0.529 | 0.684 | 0.0002 |
| segformer_b0 | all_test | 0.603 | 0.868 | 0.712 | 0.552 | 0.706 | 0.0003 |
| marinext | marida_test | 0.498 | 0.814 | 0.618 | 0.447 | 0.680 | 0.0007 |
| marinext | mados_test | 0.253 | 0.848 | 0.390 | 0.242 | 0.261 | 0.0004 |
| marinext | all_test | 0.291 | 0.836 | 0.432 | 0.275 | 0.306 | 0.0005 |
| mdd_unetpp_zeroshot | marida_test | 0.064 | 0.885 | 0.120 | 0.064 | 0.130 | 0.0134 |
| mdd_unetpp_zeroshot | mados_test | 0.037 | 0.848 | 0.072 | 0.037 | 0.045 | 0.0075 |
| mdd_unetpp_zeroshot | all_test | 0.043 | 0.858 | 0.081 | 0.042 | 0.055 | 0.0096 |
| mdd_unetpp_finetuned | marida_test | 0.712 | 0.916 | 0.801 | 0.669 | 0.856 | 0.0002 |
| mdd_unetpp_finetuned | mados_test | 0.317 | 0.720 | 0.440 | 0.282 | 0.399 | 0.0002 |
| mdd_unetpp_finetuned | all_test | 0.389 | 0.775 | 0.518 | 0.349 | 0.487 | 0.0002 |
| unet_r34_marida_only | marida_test | 0.587 | 0.924 | 0.718 | 0.560 | 0.858 | 0.0007 |
| unet_r34_marida_only | mados_test | 0.183 | 0.869 | 0.302 | 0.178 | 0.173 | 0.0019 |
| unet_r34_marida_only | all_test | 0.229 | 0.885 | 0.364 | 0.223 | 0.219 | 0.0015 |
| unet_r34_mados_only | marida_test | 0.655 | 0.864 | 0.745 | 0.594 | 0.843 | 0.0005 |
| unet_r34_mados_only | mados_test | 0.479 | 0.789 | 0.596 | 0.424 | 0.623 | 0.0008 |
| unet_r34_mados_only | all_test | 0.521 | 0.810 | 0.634 | 0.464 | 0.664 | 0.0007 |

## All classes (all_test unless noted)

| Model | Macro F1 | Debris F1 | Vegetation F1 | Oil F1 | Water F1 | Other F1 |
|---|---|---|---|---|---|---|
| random_forest | 0.678 | 0.670 | 0.896 | 0.428 | 0.825 | 0.572 |
| random_forest (marida_test) | 0.857 | 0.794 | 0.953 | 0.000 | 0.959 | 0.721 |
| random_forest (mados_test) | 0.617 | 0.628 | 0.865 | 0.455 | 0.740 | 0.399 |
| unet_r34 | 0.863 | 0.623 | 0.960 | 0.904 | 0.974 | 0.855 |
| unet_r34 (marida_test) | 0.894 | 0.794 | 0.952 | 0.000 | 0.967 | 0.864 |
| unet_r34 (mados_test) | 0.851 | 0.574 | 0.965 | 0.905 | 0.978 | 0.836 |
| segformer_b0 | 0.893 | 0.712 | 0.927 | 0.904 | 0.982 | 0.937 |
| segformer_b0 (marida_test) | 0.912 | 0.768 | 0.920 | 0.000 | 0.991 | 0.968 |
| segformer_b0 (mados_test) | 0.875 | 0.692 | 0.931 | 0.906 | 0.977 | 0.867 |
| marinext | 0.773 | 0.432 | 0.910 | 0.760 | 0.958 | 0.804 |
| marinext (marida_test) | 0.850 | 0.618 | 0.976 | 0.000 | 0.968 | 0.837 |
| marinext (mados_test) | 0.748 | 0.390 | 0.873 | 0.781 | 0.953 | 0.745 |
| unet_r34_marida_only | 0.571 | 0.364 | 0.826 | 0.000 | 0.952 | 0.713 |
| unet_r34_marida_only (marida_test) | 0.878 | 0.718 | 0.929 | 0.000 | 0.974 | 0.893 |
| unet_r34_marida_only (mados_test) | 0.497 | 0.302 | 0.781 | 0.000 | 0.941 | 0.463 |
| unet_r34_mados_only | 0.759 | 0.634 | 0.937 | 0.776 | 0.962 | 0.485 |
| unet_r34_mados_only (marida_test) | 0.703 | 0.745 | 0.890 | 0.000 | 0.938 | 0.238 |
| unet_r34_mados_only (mados_test) | 0.853 | 0.596 | 0.963 | 0.899 | 0.975 | 0.831 |

## Size and CPU speed (one 224x224 tile, 4 threads)

| Model | Params (M) | Weights (MB) | Epochs | PyTorch CPU ms | ONNX CPU ms |
|---|---|---|---|---|---|
| fdi_threshold | – | 0 | – | 4.7 | – |
| random_forest | – | 246.1 | – | 188.0 | – |
| unet_r34 | 24.5 | 98.0 | 143 | 90.7 | 57.5 |
| segformer_b0 | 3.7 | 15.0 | 162 | 53.0 | 28.4 |
| marinext | 4.2 | 17.2 | 139 | 93.1 | 37.8 |
| mdd_unetpp_zeroshot | 26.1 | 104.6 | 0 | 3092.2 | 2100.3 |
| mdd_unetpp_finetuned | 26.1 | 104.6 | 62 | 3072.9 | 2106.6 |
| unet_r34_marida_only | 24.5 | 98.0 | 172 | 92.1 | 58.6 |
| unet_r34_mados_only | 24.5 | 98.0 | 99 | 91.3 | 58.8 |

## Bangladesh preview (no labels: share of SCL water pixels each model flags)

| Model | Site | Debris | Vegetation | Oil |
|---|---|---|---|---|
| fdi_threshold | buriganga_sadarghat | 0.2246 | – | – |
| fdi_threshold | coxs_bazar | 0.0109 | – | – |
| fdi_threshold | gulshan_lake | 0.5675 | – | – |
| fdi_threshold | karnaphuli_mouth | 0.9157 | – | – |
| fdi_threshold | meghna_chandpur | 0.9891 | – | – |
| fdi_threshold | padma_mawa | 0.8921 | – | – |
| fdi_threshold | sitakunda_coast | 0.7111 | – | – |
| fdi_threshold | tanguar_haor | 0.9902 | – | – |
| random_forest | buriganga_sadarghat | 0.0033 | 0.1001 | 0.0453 |
| random_forest | coxs_bazar | 0.0014 | 0.0014 | 0.0003 |
| random_forest | gulshan_lake | 0.0004 | 0.2227 | 0.0419 |
| random_forest | karnaphuli_mouth | 0.0004 | 0.0197 | 0.0002 |
| random_forest | meghna_chandpur | 0.0008 | 0.0142 | 0.0000 |
| random_forest | padma_mawa | 0.0005 | 0.0473 | 0.0322 |
| random_forest | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| random_forest | tanguar_haor | 0.0001 | 0.9887 | 0.0000 |
| unet_r34 | buriganga_sadarghat | 0.0000 | 0.1030 | 0.0842 |
| unet_r34 | coxs_bazar | 0.0000 | 0.0000 | 0.0069 |
| unet_r34 | gulshan_lake | 0.0000 | 0.0602 | 0.1481 |
| unet_r34 | karnaphuli_mouth | 0.0000 | 0.0043 | 0.0188 |
| unet_r34 | meghna_chandpur | 0.0000 | 0.0223 | 0.0212 |
| unet_r34 | padma_mawa | 0.0000 | 0.0261 | 0.0423 |
| unet_r34 | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| unet_r34 | tanguar_haor | 0.0028 | 0.2568 | 0.0178 |
| segformer_b0 | buriganga_sadarghat | 0.0012 | 0.1004 | 0.0104 |
| segformer_b0 | coxs_bazar | 0.0008 | 0.0001 | 0.0000 |
| segformer_b0 | gulshan_lake | 0.0057 | 0.1055 | 0.0289 |
| segformer_b0 | karnaphuli_mouth | 0.0037 | 0.0050 | 0.0016 |
| segformer_b0 | meghna_chandpur | 0.0002 | 0.0437 | 0.0047 |
| segformer_b0 | padma_mawa | 0.0008 | 0.0506 | 0.0012 |
| segformer_b0 | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| segformer_b0 | tanguar_haor | 0.0002 | 0.0425 | 0.0000 |
| marinext | buriganga_sadarghat | 0.0000 | 0.0601 | 0.0000 |
| marinext | coxs_bazar | 0.0000 | 0.0000 | 0.0126 |
| marinext | gulshan_lake | 0.0000 | 0.0157 | 0.0000 |
| marinext | karnaphuli_mouth | 0.0000 | 0.0067 | 0.0042 |
| marinext | meghna_chandpur | 0.0000 | 0.0074 | 0.0000 |
| marinext | padma_mawa | 0.0000 | 0.0116 | 0.0003 |
| marinext | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| marinext | tanguar_haor | 0.0001 | 0.0280 | 0.0000 |
| mdd_unetpp_zeroshot | buriganga_sadarghat | 0.0000 | – | – |
| mdd_unetpp_zeroshot | coxs_bazar | 0.0000 | – | – |
| mdd_unetpp_zeroshot | gulshan_lake | 0.0000 | – | – |
| mdd_unetpp_zeroshot | karnaphuli_mouth | 0.0000 | – | – |
| mdd_unetpp_zeroshot | meghna_chandpur | 0.0022 | – | – |
| mdd_unetpp_zeroshot | padma_mawa | 0.0000 | – | – |
| mdd_unetpp_zeroshot | sitakunda_coast | 0.0171 | – | – |
| mdd_unetpp_zeroshot | tanguar_haor | 0.0241 | – | – |
| mdd_unetpp_finetuned | buriganga_sadarghat | 0.0000 | – | – |
| mdd_unetpp_finetuned | coxs_bazar | 0.0000 | – | – |
| mdd_unetpp_finetuned | gulshan_lake | 0.0000 | – | – |
| mdd_unetpp_finetuned | karnaphuli_mouth | 0.0000 | – | – |
| mdd_unetpp_finetuned | meghna_chandpur | 0.0000 | – | – |
| mdd_unetpp_finetuned | padma_mawa | 0.0000 | – | – |
| mdd_unetpp_finetuned | sitakunda_coast | 0.0000 | – | – |
| mdd_unetpp_finetuned | tanguar_haor | 0.0000 | – | – |
| unet_r34_marida_only | buriganga_sadarghat | 0.0026 | 0.1087 | 0.0000 |
| unet_r34_marida_only | coxs_bazar | 0.0000 | 0.0000 | 0.0000 |
| unet_r34_marida_only | gulshan_lake | 0.0002 | 0.0308 | 0.0000 |
| unet_r34_marida_only | karnaphuli_mouth | 0.0000 | 0.0101 | 0.0000 |
| unet_r34_marida_only | meghna_chandpur | 0.0020 | 0.0338 | 0.0000 |
| unet_r34_marida_only | padma_mawa | 0.0003 | 0.0184 | 0.0000 |
| unet_r34_marida_only | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| unet_r34_marida_only | tanguar_haor | 0.0287 | 0.0731 | 0.0000 |
| unet_r34_mados_only | buriganga_sadarghat | 0.0004 | 0.1087 | 0.2292 |
| unet_r34_mados_only | coxs_bazar | 0.0000 | 0.0000 | 0.0021 |
| unet_r34_mados_only | gulshan_lake | 0.0023 | 0.0289 | 0.6537 |
| unet_r34_mados_only | karnaphuli_mouth | 0.0000 | 0.0038 | 0.0209 |
| unet_r34_mados_only | meghna_chandpur | 0.0000 | 0.0207 | 0.0151 |
| unet_r34_mados_only | padma_mawa | 0.0001 | 0.0406 | 0.0497 |
| unet_r34_mados_only | sitakunda_coast | 0.0000 | 0.0000 | 0.0000 |
| unet_r34_mados_only | tanguar_haor | 0.0000 | 0.1702 | 0.0003 |

## Caveats

- MARIDA and MADOS are sea scenes (ACOLITE Rayleigh-corrected reflectance). Bangladesh crops are Sen2Cor L2A reflectance from Earth Search, so the preview has a processing and a domain gap; treat it as a visual check.
- Debris is under 1% of labelled pixels, so look at debris F1, AP and the water false-alarm rate, not accuracy.
- marinedebrisdetector expects Sentinel-2 band B9, which MARIDA and MADOS lack; B8A stands in for it.
- Floating vegetation (Sargassum, algae, organic matter) stands in for water hyacinth, which has no open labels.
- The SOS oil set's licence is not stated on Kaggle; check it before using that model outside research.
