# Evaluation & Benchmark Results

All benchmarks below were executed locally on the 7-genre mixed-audio evaluation suite (`scripts/evaluate.py`), where each test track contains synthesized multi-instrument mixes (drums + bassline + harmonic pad/chords + timing jitter + saturation/limiting) across Electronic, Hip-Hop, Pop, Rock, Metal, Funk, and Jazz.

> **Scope Note:** Because copyrighted commercial tracks cannot be bundled in the repository, these metrics measure performance on multi-genre synthetic full mixes. Evaluating against real commercial stems/transcriptions should be added to your local evaluation set for real-world validation.

## Summary Comparison

| Pipeline Configuration | Mean Event F1 | Mean Labeled F1 | Mean Class Acc (Matched) | Notes |
|---|---:|---:|---:|---|
| `hpss` + `spectral` (zero-weight baseline) | 0.5048 | 0.2490 | 0.4022 | Pure signal-processing fallback |
| `hpss` + `crnn` (calibrated) | 0.7415 | 0.5667 | 0.4817 | PyTorch `DrumCRNN` on HPSS percussive stem |
| `demucs` (`htdemucs`) + `crnn` | **0.9839** | **0.8952** | **0.6377** | Full Hybrid Demucs separation + `DrumCRNN` on RTX 4050 |

## Per-Genre Breakdown (`demucs` + `crnn`)

| Genre | GT BPM | Est BPM | Subdivision | Onset F1 | Labeled F1 | MAE (ms) | Quantised Acc |
|---|---:|---:|---|---:|---:|---:|---:|
| Electronic | 128.0 | 129.0 | 1/16 | 0.965 | 0.792 | 3.7 | 0.802 |
| Hip-Hop | 92.0 | 92.3 | 1/16 | 0.994 | 0.962 | 4.7 | 0.966 |
| Pop | 118.0 | 117.5 | 1/16 | 0.954 | 0.897 | 4.3 | 0.921 |
| Rock | 124.0 | 123.0 | 1/16 | 1.000 | 0.825 | 5.2 | 0.825 |
| Metal | 146.0 | 147.7 | 1/16 | 0.990 | 0.835 | 3.8 | 0.853 |
| Funk | 108.0 | 107.7 | 1/16 | 0.995 | 0.988 | 3.9 | 0.994 |
| Jazz | 132.0 | 132.5 | 1/8T | 0.990 | 0.967 | 5.0 | 0.978 |

Saved JSON reports: `models/eval_baseline_spectral.json`, `models/eval_crnn_hpss.json`, and `models/eval_crnn_demucs.json`.

