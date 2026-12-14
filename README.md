# AI Drum Transcriber for Ableton Live

Local AI-powered audio-to-MIDI drum transcription engine with a Max for Live device and browser-based Transcription Review Studio.

## Features

- **100% Local Processing:** Runs locally on GPU (CUDA) or CPU with no external cloud API or subscription.
- **Audio Support:** Validates and loads WAV, MP3, AIFF, FLAC, and OGG (mono/stereo/multi-channel, variable sample rates & bit depths) without modifying source files.
- **Multi-Stage Transcription Pipeline:**
  - **Stage A (`engine/audio/preprocessing.py`):** Audio validation, resampling to 44.1 kHz, peak/RMS/clipping diagnostics, silence region detection, and waveform summary extraction.
  - **Stage B (`engine/music/tempo.py`, `beat_tracking.py`):** Percussive onset envelope, tempogram BPM & variable-tempo tracking, beat/downbeat/bar estimation, and 4/4 vs 3/4 meter scoring with manual override support.
  - **Stage C (`engine/audio/separation.py`):** Hybrid Demucs (`demucs-infer` `htdemucs`) drum stem separation with SHA-256 stem disk caching and automatic HPSS fallback.
  - **Stage D (`engine/detection/onset_detection.py`):** Multi-band spectral flux onset detection (low, mid, high, full-band) with sample-level transient refinement and decay estimation.
  - **Stage E (`engine/detection/classification.py`, `models/drum_crnn.py`):** Modular multi-label drum classifier supporting simultaneous hits across 13 classes (`kick`, `snare`, `clap`, `closed_hihat`, `pedal_hihat`, `open_hihat`, `low_tom`, `mid_tom`, `high_tom`, `crash`, `ride`, `shaker`, `other_percussion`), velocity estimation, ghost-note detection, and duration estimation.
  - **Stage F (`engine/music/quantization.py`, `engine/detection/arrangement.py`):** Automatic & manual subdivision (`1/4`, `1/8`, `1/16`, `1/32`, `1/8T`, `1/16T`), swing/triplet protection, configurable quantisation strength (`0%`, `50%`, `75%`, `100%`), post-analysis re-quantisation without re-analysing audio, and section/fill arrangement reconstruction.
- **Ableton Live MIDI Output (`engine/midi/generator.py`):**
  - **Mode 1 (`single_track`):** Single MIDI track with GM / custom Drum Rack note mappings.
  - **Mode 2 (`separate_tracks`):** Separate MIDI tracks for Kick, Snare, Hi-Hat, Cymbals, Toms, and Percussion.
- **Transcription Review Studio & Max for Live Integration:**
  - Local FastAPI IPC server (`127.0.0.1:8742`) serving an interactive waveform + 13-row drum piano-roll editor with synthesized drum playback preview.
  - Max for Live device (`ableton-device/max-for-live/AI_Drum_Transcriber.amxd` + `.maxpat`, `ai_drum_bridge.js`, `live_midi_clip.js`) using `node.script` and `LiveAPI` (`add_new_notes` / Live 10 `set_notes` fallback).

## Quick Start

### 1. Install Dependencies

Windows PowerShell:
```powershell
.\scripts\install.ps1
```

macOS / Linux:
```bash
bash scripts/install.sh
```

### 2. Optional: Train Local `DrumCRNN` Multi-Label Weights

```powershell
.\.venv\Scripts\python.exe scripts/train_drum_crnn.py --epochs 20 --samples 350
```

### 3. CLI Transcription

```powershell
.\.venv\Scripts\python.exe -m engine.main transcribe path\to\song.mp3 -o output\drums.mid --mode single_track
```

### 4. Start Local Server & Review Studio / Max for Live Bridge

```powershell
.\.venv\Scripts\python.exe -m engine.main serve
```

Then open `http://127.0.0.1:8742/` in a browser, or load `ableton-device/max-for-live/AI_Drum_Transcriber.amxd` in Ableton Live. See [ABLETON_INTEGRATION.md](ableton-device/documentation/ABLETON_INTEGRATION.md) for full Max for Live instructions and [MODEL_LICENSES.md](models/MODEL_LICENSES.md) for model licensing details.

## Evaluation & Tests

Run unit and API tests:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Run multi-genre evaluation benchmark:
```powershell
.\.venv\Scripts\python.exe scripts/evaluate.py --separation hpss --detector hybrid
```

