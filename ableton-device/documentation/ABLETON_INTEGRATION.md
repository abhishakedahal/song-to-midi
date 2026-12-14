# Ableton Live & Max for Live Integration Guide

## Overview

The `ableton-device/max-for-live/` directory provides:

- `AI_Drum_Transcriber.amxd`: Max for Live MIDI Effect container (`.amxd`)
- `AI_Drum_Transcriber.maxpat`: Editable Max patcher JSON source
- `ai_drum_bridge.js`: Asynchronous Node for Max (`node.script`) HTTP IPC client communicating with the local Python engine on `http://127.0.0.1:8742`
- `live_midi_clip.js`: Max `js` script using the Ableton Live Object Model (`LiveAPI`) to create MIDI clips and write notes directly into Ableton Live

## Setup in Ableton Live

1. Start the local Python processing engine on your computer:
   ```powershell
   .\.venv\Scripts\python.exe -m engine.main serve
   ```
   (Or run `scripts/start_engine.ps1`.)

2. Open **Ableton Live** (Live 10, 11, or 12 Suite, or Live Standard with the Max for Live add-on).

3. Create or select a MIDI track containing an **Ableton Drum Rack** (or any MIDI drum instrument).

4. Drag `ableton-device/max-for-live/AI_Drum_Transcriber.amxd` onto the MIDI track before the Drum Rack.
   > **Note:** If your version of Ableton Live asks to re-save or refuses an externally packaged `.amxd`, drop a blank **Max MIDI Effect** onto the track, click its **Edit** button to open Max, choose **File -> Open** on `AI_Drum_Transcriber.maxpat`, verify `ai_drum_bridge.js` and `live_midi_clip.js` are in the same folder, and save it as a native `.amxd` inside Ableton Live.

## Workflow Inside Ableton Live

1. Click **Select Audio** and choose a WAV, MP3, or AIFF song.
2. Choose **Sep** (`demucs` for mixed songs, `hpss` for fast local fallback, `none` for isolated drum stems), **Ghost** notes toggle, and **Mode** (`Single Track` or `Separate Tracks`).
3. Click **Analyse**. The device stays non-blocking while the Python engine processes the audio in the background and reports progress states (`loading_audio` -> `separating_stems` -> `detecting_events` -> `classifying_instruments` -> `reconstructing_patterns` -> `completed`).
4. Adjust **BPM**, **Meter**, **Grid** subdivision (`auto`, `1/4`, `1/8`, `1/16`, `1/32`, `1/8T`, `1/16T`), or **Quant** (`1.0`, `0.75`, `0.5`, `0.0`) and click **Apply Grid** to re-quantise immediately without re-running audio analysis.
5. Click **Review Studio** to open `http://127.0.0.1:8742/` in your browser for waveform inspection, piano-roll hit editing, and synthesized drum preview.
6. Click **Insert MIDI Clip** to create an editable clip directly in Ableton Live (using `add_new_notes` on Live 11+/12 with automatic Live 10 `set_notes` fallback), or **Export .mid** to save a standard MIDI file.

## Compatibility & Troubleshooting

- **Supported Live versions:** Ableton Live 11 / 12 with Max 8.x / 9.x (Live 10 supported via `set_notes` fallback in `live_midi_clip.js`).
- **Node for Max error / Cannot reach engine:** Verify the Python server is running on `127.0.0.1:8742` (`curl http://127.0.0.1:8742/health`) and no local firewall blocks loopback connections.
- **Audio file path on macOS:** `ai_drum_bridge.js` strips `Macintosh HD:` prefixes produced by Max `opendialog` automatically.
- **Verification note:** Because Ableton Live / Max for Live is not installed in the build environment used to author this repository, end-to-end loading of `.amxd` inside Ableton Live must be verified on a workstation with Ableton Live + Max for Live installed.

