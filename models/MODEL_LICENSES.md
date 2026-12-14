# Models, Weights & Licensing

All core source code in this repository is released under the **MIT License** (`LICENSE`).
Large pretrained weights and copyrighted audio files are **never** committed to version control.

## Included / Supported Models

| Component | Model / Library | License | Notes |
|---|---|---|---|
| Source Separation | `demucs-infer` (`htdemucs`, `htdemucs_ft`) | **MIT License** | Inference-only Python 3.12+ fork of Meta Hybrid Demucs. Weights (~80–160 MB) download automatically on first run into Torch Hub cache. |
| Separation Fallback | `librosa` HPSS | **ISC License** | Pure local signal-processing harmonic/percussive separator used automatically if Demucs is unavailable or disabled. |
| Multi-Label Drum Classifier | `DrumCRNN` (`engine/detection/models/drum_crnn.py`) | **MIT License** | Custom PyTorch 2-channel log-Mel + flux CRNN predicting 13 drum classes + velocities simultaneously. Weights can be trained locally with `scripts/train_drum_crnn.py`. |
| Acoustic Baseline Classifier | `SpectralAcousticClassifier` | **MIT License** | Zero-weight multi-zone spectral & temporal transient classifier; automatic fallback when `drum_crnn_v1.pt` is absent. |
| Optional External Adapters | `ADTOF` / `ADTOF-pytorch` (not bundled) | **CC BY-NC-SA 4.0** (Non-Commercial) | Not bundled or required. If you integrate ADTOF checkpoints separately, note their non-commercial share-alike license restriction. |

## Training / Reproducing `DrumCRNN` Weights Locally

```powershell
.\.venv\Scripts\python.exe scripts/train_drum_crnn.py --epochs 20 --samples 350
```

This writes `models/weights/drum_crnn_v1.pt` (gitignored).

