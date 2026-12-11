# AGMA-PESS
Deep learning based video sequence selector for infants GMA


AGMA-PESS is a python (PyQt5) based application developed to facilitate the selection of general movements sequences from videos. 

<img width="1427" height="586" alt="image" src="https://github.com/user-attachments/assets/98d3d92c-fb4b-43a4-b200-851ea8a6528d" />




## Installation
Download the ready-to-use version, which needs no Python, from [here](https://drive.google.com/drive/folders/1fsoi88-NYPsSb9SBCgcLPrs-1JIxiuL5?usp=sharing):
- Windows: `AGMA-PESS_windows_installer.exe`
- macOS: `AGMA-PESS_MacOS_installer.dmg`

## How to run AGMA-PESS
AGMA-PESS runs its two deep-learning models (RTMDet-tiny to find the infant, DarkPose HRNet-W32 for the pose) with [ONNX Runtime](https://onnxruntime.ai). It needs no PyTorch or CUDA installation and runs on Windows, macOS and Linux. It uses the GPU where it helps (DirectML on any Windows GPU, CUDA on NVIDIA, CoreML on Mac) and the CPU otherwise.

To run it from the source code instead:
1. Clone this repository and install the requirements (Python 3.9 or newer):
   ```
   pip install -r requirements.txt
   ```
2. Put the two ONNX models, `rtmdet_tiny.onnx` and `pose_hrnet.onnx` (available [here](https://drive.google.com/drive/folders/1fsoi88-NYPsSb9SBCgcLPrs-1JIxiuL5?usp=sharing)), in the `models` folder.
3. Run `python AGMA-PESS.py`.

### Project layout
```
AGMA-PESS.py            starts the app
agma_pess/              the app's code
  windows.py            the three windows and the background workers
  pose_engine.py        infant detection and pose estimation (ONNX Runtime)
  sequence_analysis.py  movement signal and sequence selection
  video_tools.py        ffmpeg lookup and sequence cutting
  drawing.py            skeleton drawing and Excel column names
  ui/                   window layouts
  hrnet/                pose configuration and heatmap decoding (from HRNet / DarkPose)
assets/                 images, icons and the French translation
config/                 settings.json and the pose model configuration
models/                 the two ONNX models
```

The models run on the GPU when one is found, otherwise on the CPU.

### Settings
`config/settings.json`:

| Setting | Default | Meaning |
|---|---|---|
| `device` | `auto` | `auto` uses the GPU if one is found, otherwise the CPU; `cpu` always uses the CPU |
| `detection_threshold` | `0.4` | Confidence needed to count a detection as a person |
| `detection_overlap` | `0.4` | Two boxes overlapping more than this (intersection over union) are taken as the same person |
| `batch_size` | `4` | Crops sent to the pose model together |
| `movement_min_confidence` | `0.2` | Sequence Selector: joints below this confidence are ignored |
| `movement_min_visible_joints` | `6` | Sequence Selector: with fewer reliable joints the frame counts as no movement |
| `movement_smoothing_seconds` | `3` | Sequence Selector: moving-average window of the movement signal |
| `exact_cuts` | `true` | Re-encode the sequences so they start exactly at the selected second (`false` copies the streams: instant, but starts at the previous keyframe) |

### Sequence Selector: movement signal
One frame per second is analysed. The movement between two analysed frames is the sum of the distances moved by the reliable joints, in percent of the infant's size (the diagonal of the detection box), so it does not depend on the camera distance. Joints with low confidence are left out, the signal is smoothed, and parts of the video where another person is in view are marked in red and never selected. The selected sequences are shown in green on the graph.

Note: this signal differs from the one described in the 2024 article (raw pixel distances, no confidence filtering, smoothing or exclusion), so selected sequences can differ from the previous version. The infant is now found with RTMDet-tiny instead of Faster R-CNN (about 14 times faster on a CPU); on a test video the keypoints moved by 3 px (median) and the selected sequences by at most 1 or 2 seconds.

### Tutorial
A video tutorial of AGMA-PESS is avaliable online [here](https://www.frontiersin.org/journals/pediatrics/articles/10.3389/fped.2024.1465632/full#supplementary-material)

## Licence
Copyright (C) 2024 AGMA-PESS Authors.

AGMA-PESS is free software: you can redistribute it and/or modify it under the terms of the [GNU General Public License version 3](LICENSE). It is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. Its source code is in this repository.

It includes third-party components under their own licences, all compatible with GPLv3; see [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).

## Citation
If you use this code, please cite:

- Soualmi A, Alata O, Ducottet C, Petitjean-Robert A, Plat A, Patural H,  Giraud A. AGMA-PESS: a deep learning-based infant pose estimator and sequence selector software for general movement assessment. Frontiers in Pediatrics. 2024; doi: 12. 10.3389/fped.2024.1465632. 

- Soualmi A, Ducottet C, Patural H, Giraud A, Alata O. A 3D pose estimation framework for preterm infants hospitalized in the Neonatal Unit. Multimedia Tools and Applications. 2023; doi: 10.1007/s11042-023-16333-6.




Many thanks for the authors of the following works:
```
@inproceedings{sun2019deep,
  title={Deep High-Resolution Representation Learning for Human Pose Estimation},
  author={Sun, Ke and Xiao, Bin and Liu, Dong and Wang, Jingdong},
  booktitle={CVPR},
  year={2019}
}

@InProceedings{Zhang_2020_CVPR,
    author = {Zhang, Feng and Zhu, Xiatian and Dai, Hanbin and Ye, Mao and Zhu, Ce},
    title = {Distribution-Aware Coordinate Representation for Human Pose Estimation},
    booktitle = {IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)},
    month = {June},
    year = {2020}
}

@misc{lyu2022rtmdet,
    title={RTMDet: An Empirical Study of Designing Real-Time Object Detectors},
    author={Chengqi Lyu and Wenwei Zhang and Haian Huang and Yue Zhou and Yudong Wang and Yanyi Liu and Shilong Zhang and Kai Chen},
    year={2022},
    eprint={2212.07784},
    archivePrefix={arXiv}
}
```
The person detector uses the RTMDet-tiny weights from [MMDetection](https://github.com/open-mmlab/mmdetection) (OpenMMLab, Apache License 2.0), converted to ONNX. The licences of all third-party components are in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt).
