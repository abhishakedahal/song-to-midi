"""Unit tests for Stage A audio loading, validation, and preprocessing."""

from __future__ import annotations

import numpy as np
import pytest
import soundfile as sf

from engine.audio.preprocessing import AudioValidationError, load_and_preprocess_audio
from engine.config import AudioConfig


def test_load_mono_and_resample_without_modifying_source(tmp_path):
    sr = 22050
    t = np.linspace(0, 1.0, sr, endpoint=False, dtype=np.float32)
    wave = 0.5 * np.sin(2.0 * np.pi * 100.0 * t)
    wav_path = tmp_path / "mono_22k.wav"
    sf.write(wav_path, wave, sr, subtype="PCM_16")
    orig_bytes = wav_path.read_bytes()

    loaded = load_and_preprocess_audio(wav_path, AudioConfig(target_sample_rate=44100))

    assert loaded.sample_rate == 44100
    assert loaded.samples.shape[0] == 2
    assert loaded.mono.shape[0] == pytest.approx(44100, abs=10)
    assert loaded.metadata.original_sample_rate == 22050
    assert loaded.metadata.original_channels == 1
    assert len(loaded.metadata.waveform_peaks) > 0
    assert wav_path.read_bytes() == orig_bytes


def test_load_aiff_and_detect_silence_regions(tmp_path):
    sr = 44100
    active = 0.4 * np.sin(2.0 * np.pi * 80.0 * np.linspace(0, 0.5, int(sr * 0.5), endpoint=False))
    silence = np.zeros(int(sr * 0.8), dtype=np.float32)
    stereo = np.stack([np.concatenate([active, silence, active]), np.concatenate([active, silence, active])], axis=1)
    aiff_path = tmp_path / "test.aiff"
    sf.write(aiff_path, stereo, sr, format="AIFF")

    loaded = load_and_preprocess_audio(aiff_path)
    assert loaded.metadata.format_name == "AIFF"
    assert len(loaded.metadata.silence_regions) >= 1
    region = loaded.metadata.silence_regions[0]
    assert region.start_seconds >= 0.45
    assert region.end_seconds <= 1.4


def test_validation_rejects_missing_empty_silent_and_unsupported(tmp_path):
    with pytest.raises(AudioValidationError):
        load_and_preprocess_audio(tmp_path / "missing.wav")

    bad_ext = tmp_path / "bad.txt"
    bad_ext.write_text("not audio", encoding="utf-8")
    with pytest.raises(AudioValidationError):
        load_and_preprocess_audio(bad_ext)

    empty_wav = tmp_path / "empty.wav"
    empty_wav.write_bytes(b"")
    with pytest.raises(AudioValidationError):
        load_and_preprocess_audio(empty_wav)

    silent_wav = tmp_path / "silent.wav"
    sf.write(silent_wav, np.zeros(44100, dtype=np.float32), 44100)
    with pytest.raises(AudioValidationError):
        load_and_preprocess_audio(silent_wav)

