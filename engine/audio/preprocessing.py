"""Stage A: Audio validation, loading, standardisation, and signal analysis."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from engine.config import AudioConfig
from engine.types import AudioMetadata, LoadedAudio, SilenceRegion

SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".aiff", ".aif", ".flac", ".ogg"}


class AudioValidationError(ValueError):
    """Raised when an input audio file fails validation or cannot be decoded."""


def _compute_file_hash(path: Path, chunk_size: int = 1024 * 1024) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            hasher.update(chunk)
    return hasher.hexdigest()


def _db_from_amplitude(val: float, floor_db: float = -120.0) -> float:
    if val <= 0.0 or not math.isfinite(val):
        return floor_db
    return float(max(floor_db, 20.0 * math.log10(val)))


def _detect_silence_regions(
    mono: np.ndarray,
    sample_rate: int,
    threshold_db: float,
    min_duration_sec: float,
) -> list[SilenceRegion]:
    if mono.size == 0:
        return []

    frame_length = max(256, int(0.05 * sample_rate))
    hop_length = max(128, frame_length // 2)
    rms = librosa.feature.rms(y=mono, frame_length=frame_length, hop_length=hop_length)[0]
    rms_db = 20.0 * np.log10(np.maximum(rms, 1e-9))

    silent_mask = rms_db <= threshold_db
    regions: list[SilenceRegion] = []
    in_silence = False
    start_frame = 0

    for idx, is_silent in enumerate(silent_mask):
        if is_silent and not in_silence:
            in_silence = True
            start_frame = idx
        elif not is_silent and in_silence:
            in_silence = False
            start_sec = float(start_frame * hop_length / sample_rate)
            end_sec = float(idx * hop_length / sample_rate)
            if end_sec - start_sec >= min_duration_sec:
                regions.append(
                    SilenceRegion(
                        start_seconds=round(start_sec, 4),
                        end_seconds=round(end_sec, 4),
                        mean_db=round(float(np.mean(rms_db[start_frame:idx])), 2),
                    )
                )

    if in_silence:
        start_sec = float(start_frame * hop_length / sample_rate)
        end_sec = float(len(mono) / sample_rate)
        if end_sec - start_sec >= min_duration_sec:
            regions.append(
                SilenceRegion(
                    start_seconds=round(start_sec, 4),
                    end_seconds=round(end_sec, 4),
                    mean_db=round(float(np.mean(rms_db[start_frame:])), 2),
                )
            )
    return regions


def _compute_waveform_peaks(mono: np.ndarray, num_points: int) -> list[float]:
    if mono.size == 0 or num_points <= 0:
        return []
    n = mono.size
    if n <= num_points:
        return [round(float(abs(x)), 4) for x in mono]
    bin_size = n / num_points
    peaks: list[float] = []
    for i in range(num_points):
        s = int(i * bin_size)
        e = max(s + 1, int((i + 1) * bin_size))
        peaks.append(round(float(np.max(np.abs(mono[s:e]))), 4))
    return peaks


def _read_audio_raw(path: Path) -> tuple[np.ndarray, int, str]:
    """Read audio with soundfile first, falling back to librosa/audioread if needed."""
    try:
        info = sf.info(str(path))
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
        # Transpose to (channels, samples)
        return data.T, int(sr), info.format or path.suffix.lstrip(".").upper()
    except Exception as sf_exc:
        try:
            y, sr = librosa.load(str(path), sr=None, mono=False)
            arr = np.asarray(y, dtype=np.float32)
            if arr.ndim == 1:
                arr = arr[np.newaxis, :]
            return arr, int(sr), path.suffix.lstrip(".").upper()
        except Exception as lr_exc:
            raise AudioValidationError(
                f"Failed to decode audio file '{path.name}': {sf_exc}; fallback failed: {lr_exc}"
            ) from lr_exc


def load_and_preprocess_audio(
    file_path: str | Path,
    config: AudioConfig | None = None,
) -> LoadedAudio:
    """Validate, load, and standardise an audio file without modifying the source file.

    Returns stereo/mono float32 audio standardised to ``config.target_sample_rate``
    alongside waveform, loudness, clipping, and silence diagnostics.
    """
    cfg = config or AudioConfig()
    path = Path(file_path)

    if not path.exists() or not path.is_file():
        raise AudioValidationError(f"Audio file does not exist: {file_path}")

    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise AudioValidationError(
            f"Unsupported audio format '{ext}'. Supported formats: {supported}."
        )

    if path.stat().st_size == 0:
        raise AudioValidationError(f"Audio file is empty (0 bytes): {path.name}")

    raw, original_sr, format_name = _read_audio_raw(path)
    if raw.size == 0 or original_sr <= 0:
        raise AudioValidationError(f"Audio file contains no valid audio samples: {path.name}")

    if not np.all(np.isfinite(raw)):
        raw = np.nan_to_num(raw, nan=0.0, posinf=1.0, neginf=-1.0)

    original_channels = int(raw.shape[0])
    duration_seconds = float(raw.shape[1] / original_sr)

    if duration_seconds < 0.2:
        raise AudioValidationError(
            f"Audio file is too short ({duration_seconds:.3f}s). Minimum duration is 0.20s."
        )
    if duration_seconds > cfg.max_duration_seconds:
        raise AudioValidationError(
            f"Audio file duration ({duration_seconds:.1f}s) exceeds maximum "
            f"allowed ({cfg.max_duration_seconds}s)."
        )

    # Standardise channel layout to stereo (2, N) for Demucs or mono if configured
    if original_channels == 1:
        stereo = np.repeat(raw, 2, axis=0)
    elif original_channels == 2:
        stereo = raw
    else:
        # Downmix multi-channel (>2) cleanly to stereo by averaging pairs / folding
        left = np.mean(raw[0::2], axis=0)
        right = np.mean(raw[1::2], axis=0) if original_channels > 1 else left
        stereo = np.stack([left, right], axis=0)

    target_sr = int(cfg.target_sample_rate)
    if original_sr != target_sr:
        resampled_channels = [
            librosa.resample(stereo[ch], orig_sr=original_sr, target_sr=target_sr)
            for ch in range(stereo.shape[0])
        ]
        min_len = min(len(c) for c in resampled_channels)
        stereo = np.stack([c[:min_len] for c in resampled_channels], axis=0).astype(np.float32)
    else:
        stereo = stereo.astype(np.float32, copy=False)

    mono = np.mean(stereo, axis=0, dtype=np.float32)

    peak_amp = float(np.max(np.abs(mono))) if mono.size else 0.0
    rms_amp = float(np.sqrt(np.mean(mono**2))) if mono.size else 0.0
    peak_db = _db_from_amplitude(peak_amp)
    rms_db = _db_from_amplitude(rms_amp)
    dynamic_range_db = float(max(0.0, peak_db - rms_db))
    clipping_ratio = float(np.mean(np.abs(stereo) >= 0.999)) if stereo.size else 0.0

    warnings: list[str] = []
    if peak_amp < 1e-5:
        raise AudioValidationError(
            f"Audio file '{path.name}' appears completely silent (peak {peak_db:.1f} dB)."
        )
    if clipping_ratio > 0.005:
        warnings.append(
            f"Audio exhibits potential clipping/heavy limiting ({clipping_ratio * 100:.2f}% samples >= -0.01 dBFS)."
        )
    if rms_db < -35.0:
        warnings.append(
            f"Audio signal level is very quiet (RMS {rms_db:.1f} dB); normalisation applied internally during analysis."
        )
    if duration_seconds > 420:
        warnings.append(
            f"Long audio file ({duration_seconds / 60:.1f} min); source separation may take longer."
        )

    silence_regions = _detect_silence_regions(
        mono=mono,
        sample_rate=target_sr,
        threshold_db=cfg.silence_threshold_db,
        min_duration_sec=cfg.min_silence_duration_sec,
    )
    waveform_peaks = _compute_waveform_peaks(mono, cfg.waveform_summary_points)
    file_hash = _compute_file_hash(path)

    samples = mono[np.newaxis, :] if cfg.mono_for_analysis else stereo

    metadata = AudioMetadata(
        file_path=str(path.resolve()),
        file_name=path.name,
        format_name=format_name,
        original_sample_rate=original_sr,
        sample_rate=target_sr,
        original_channels=original_channels,
        duration_seconds=round(duration_seconds, 4),
        peak_db=round(peak_db, 2),
        rms_db=round(rms_db, 2),
        dynamic_range_db=round(dynamic_range_db, 2),
        clipping_ratio=round(clipping_ratio, 6),
        file_hash=file_hash,
        silence_regions=silence_regions,
        waveform_peaks=waveform_peaks,
        warnings=warnings,
    )

    return LoadedAudio(
        samples=samples,
        mono=mono,
        sample_rate=target_sr,
        metadata=metadata,
    )

