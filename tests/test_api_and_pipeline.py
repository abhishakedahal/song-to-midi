"""End-to-end tests for pipeline, arrangement reconstruction, requantisation, and FastAPI IPC."""

from __future__ import annotations

import time

import mido
import soundfile as sf
from fastapi.testclient import TestClient

from engine.api.server import create_app
from engine.config import load_config
from engine.evaluation.synthetic_dataset import generate_synthetic_song
from engine.pipeline import TranscriptionOverrides, export_transcription_midi, requantize_result, transcribe_audio
from engine.types import MidiOutputMode, Subdivision


def test_full_pipeline_and_requantize_without_reanalysis(tmp_path):
    song = generate_synthetic_song(genre="rock", bpm=120.0, num_bars=6, seed=101, mix_interference_level=0.2)
    wav_path = tmp_path / "rock_mix.wav"
    sf.write(wav_path, song.mix_stereo.T, song.sample_rate)

    cfg = load_config()
    result = transcribe_audio(
        wav_path,
        config=cfg,
        overrides=TranscriptionOverrides(separation_backend="hpss", detection_backend="spectral"),
    )

    assert len(result.events) > 10
    assert len(result.musical_grid.bars) >= 4
    assert len(result.sections) >= 1

    # Requantise to 1/8 note with 50% strength without touching audio
    req_res = requantize_result(
        result,
        bpm=120.0,
        subdivision=Subdivision.EIGHTH,
        quantization_strength=0.5,
    )
    assert req_res.musical_grid.subdivision == Subdivision.EIGHTH
    assert req_res.quantization_strength == 0.5

    out_mid = export_transcription_midi(req_res, tmp_path / "out.mid", mode=MidiOutputMode.SINGLE_TRACK, config=cfg)
    mid = mido.MidiFile(out_mid)
    assert len(mid.tracks) == 1
    assert any(m.type == "note_on" and m.velocity > 0 for m in mid.tracks[0])


def test_fastapi_endpoints_lifecycle_upload_edit_ableton_notes_and_export(tmp_path):
    song = generate_synthetic_song(genre="electronic", bpm=128.0, num_bars=4, seed=202, mix_interference_level=0.15)
    wav_path = tmp_path / "edm.wav"
    sf.write(wav_path, song.mix_stereo.T, song.sample_rate)

    app = create_app(load_config())
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    # Submit local file analysis
    resp = client.post(
        "/api/jobs/analyze",
        json={
            "file_path": str(wav_path),
            "separation_backend": "hpss",
            "detection_backend": "spectral",
        },
    )
    assert resp.status_code == 200
    job_id = resp.json()["job_id"]

    # Poll until completed
    state = "idle"
    for _ in range(120):
        st = client.get(f"/api/jobs/{job_id}/status").json()
        state = st["state"]
        if state in ("completed", "error"):
            break
        time.sleep(0.15)
    assert state == "completed"

    res_json = client.get(f"/api/jobs/{job_id}/result").json()
    assert len(res_json["events"]) > 5

    # Requantize endpoint
    rq = client.post(
        f"/api/jobs/{job_id}/requantize",
        json={"subdivision": "1/16", "quantization_strength": 0.75},
    )
    assert rq.status_code == 200
    assert rq.json()["quantization_strength"] == 0.75

    # Ableton Live Object Model notes payload
    lom = client.get(f"/api/jobs/{job_id}/ableton-notes?mode=single_track")
    assert lom.status_code == 200
    lom_data = lom.json()
    assert lom_data["clip_length_beats"] >= 4.0
    assert len(lom_data["tracks"]) == 1
    assert len(lom_data["tracks"][0]["notes"]) > 0

    # Edit events endpoint
    edited_events = [
        {"instrument": "kick", "time_seconds": 0.0, "velocity": 120, "duration_seconds": 0.12},
        {"instrument": "snare", "time_seconds": 0.5, "velocity": 110, "duration_seconds": 0.12},
    ]
    upd = client.put(f"/api/jobs/{job_id}/events", json={"events": edited_events})
    assert upd.status_code == 200
    assert len(upd.json()["events"]) == 2

    # Export MIDI bytes
    exp = client.post(f"/api/jobs/{job_id}/export", json={"mode": "separate_tracks"})
    assert exp.status_code == 200
    assert exp.content.startswith(b"MThd")

