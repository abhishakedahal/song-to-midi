"""Stage C: Drum source separation using Demucs with caching and HPSS fallback."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import librosa
import numpy as np
import torch

from engine.config import PROJECT_ROOT, SeparationConfig
from engine.types import LoadedAudio, SeparatedStems

logger = logging.getLogger(__name__)


def _resolve_device(requested: str) -> str:
    if requested != "auto":
        return requested
    return "cuda" if torch.cuda.is_available() else "cpu"


def _hpss_fallback(audio: LoadedAudio, warning: str | None = None) -> SeparatedStems:
    """Extract percussive component using librosa HPSS as a reliable local fallback."""
    percussive = librosa.effects.hpss(audio.mono, margin=(1.0, 2.5))[1].astype(np.float32)
    drums_stereo = np.stack([percussive, percussive], axis=0)
    return SeparatedStems(
        drums=drums_stereo,
        drums_mono=percussive,
        mix_mono=audio.mono,
        sample_rate=audio.sample_rate,
        backend="hpss",
        model_name="librosa_hpss",
        used_fallback=True,
        cache_hit=False,
        warning=warning,
    )


def _separate_with_demucs(
    audio: LoadedAudio,
    cfg: SeparationConfig,
    device: str,
) -> np.ndarray:
    """Run Demucs inference on stereo audio and return the isolated drum stem."""
    from demucs_infer.apply import apply_model
    from demucs_infer.pretrained import get_model

    model = get_model(cfg.model_name)
    model.to(device)
    model.eval()

    model_sr = int(getattr(model, "samplerate", audio.sample_rate))
    stereo = audio.samples
    if stereo.ndim == 1:
        stereo = np.stack([stereo, stereo], axis=0)
    elif stereo.shape[0] == 1:
        stereo = np.repeat(stereo, 2, axis=0)

    if audio.sample_rate != model_sr:
        stereo_proc = np.stack(
            [
                librosa.resample(stereo[ch], orig_sr=audio.sample_rate, target_sr=model_sr)
                for ch in range(2)
            ],
            axis=0,
        ).astype(np.float32)
    else:
        stereo_proc = stereo.astype(np.float32, copy=False)

    # Normalise input per Demucs standard practice to avoid numerical drift
    ref = stereo_proc.mean(axis=0)
    mean = float(ref.mean())
    std = float(ref.std()) + 1e-8
    norm_stereo = (stereo_proc - mean) / std

    wav_tensor = torch.from_numpy(norm_stereo).unsqueeze(0).to(device)
    with torch.no_grad():
        sources = apply_model(
            model,
            wav_tensor,
            device=device,
            shifts=max(0, int(cfg.shifts)),
            split=True,
            overlap=float(cfg.overlap),
            segment=float(cfg.segment_seconds),
            progress=False,
        )

    sources_np = sources.squeeze(0).detach().cpu().numpy()
    source_names = list(getattr(model, "sources", ["drums", "bass", "other", "vocals"]))
    if "drums" not in source_names:
        raise RuntimeError(f"Demucs model '{cfg.model_name}' does not expose a 'drums' stem: {source_names}")

    drum_idx = source_names.index("drums")
    drums_stem = (sources_np[drum_idx] * std + mean).astype(np.float32)

    if model_sr != audio.sample_rate:
        drums_stem = np.stack(
            [
                librosa.resample(drums_stem[ch], orig_sr=model_sr, target_sr=audio.sample_rate)
                for ch in range(drums_stem.shape[0])
            ],
            axis=0,
        ).astype(np.float32)

    # Match exact length of input audio
    target_len = audio.mono.shape[0]
    if drums_stem.shape[1] > target_len:
        drums_stem = drums_stem[:, :target_len]
    elif drums_stem.shape[1] < target_len:
        pad = target_len - drums_stem.shape[1]
        drums_stem = np.pad(drums_stem, ((0, 0), (0, pad)), mode="constant")

    return drums_stem


def separate_drums(
    audio: LoadedAudio,
    config: SeparationConfig | None = None,
    progress_callback: Callable[[str, float], None] | None = None,
) -> SeparatedStems:
    """Separate the drum stem from a full mix, with disk caching and HPSS fallback."""
    cfg = config or SeparationConfig()

    if not cfg.enabled or cfg.backend == "none":
        return SeparatedStems(
            drums=audio.samples,
            drums_mono=audio.mono,
            mix_mono=audio.mono,
            sample_rate=audio.sample_rate,
            backend="direct",
            model_name="none",
            used_fallback=False,
            cache_hit=False,
        )

    if cfg.backend == "hpss":
        if progress_callback:
            progress_callback("Running HPSS percussive separation...", 0.5)
        return _hpss_fallback(audio, warning=None)

    cache_path: Path | None = None
    if cfg.cache_stems:
        cache_dir = Path(cfg.cache_dir)
        if not cache_dir.is_absolute():
            cache_dir = PROJECT_ROOT / cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_path = cache_dir / f"{audio.metadata.file_hash[:16]}_{cfg.model_name}_{audio.sample_rate}.npy"
        if cache_path.exists():
            try:
                drums_cached = np.load(cache_path).astype(np.float32)
                if drums_cached.ndim == 2 and drums_cached.shape[1] == audio.mono.shape[0]:
                    if progress_callback:
                        progress_callback("Loaded cached Demucs drum stem", 1.0)
                    return SeparatedStems(
                        drums=drums_cached,
                        drums_mono=np.mean(drums_cached, axis=0, dtype=np.float32),
                        mix_mono=audio.mono,
                        sample_rate=audio.sample_rate,
                        backend="demucs",
                        model_name=cfg.model_name,
                        used_fallback=False,
                        cache_hit=True,
                    )
            except Exception as exc:
                logger.warning("Ignoring corrupt cached stem %s: %s", cache_path, exc)

    device = _resolve_device(cfg.device)
    if progress_callback:
        progress_callback(f"Separating drums with {cfg.model_name} on {device}...", 0.2)

    try:
        try:
            drums_stem = _separate_with_demucs(audio, cfg, device)
        except RuntimeError as cuda_exc:
            if device.startswith("cuda"):
                logger.warning("Demucs CUDA separation failed (%s); retrying on CPU.", cuda_exc)
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                drums_stem = _separate_with_demucs(audio, cfg, "cpu")
            else:
                raise

        if cache_path is not None:
            try:
                np.save(cache_path, drums_stem)
            except Exception as cache_exc:
                logger.warning("Failed to save stem cache %s: %s", cache_path, cache_exc)

        if progress_callback:
            progress_callback("Drum stem separation complete", 1.0)

        return SeparatedStems(
            drums=drums_stem,
            drums_mono=np.mean(drums_stem, axis=0, dtype=np.float32),
            mix_mono=audio.mono,
            sample_rate=audio.sample_rate,
            backend="demucs",
            model_name=cfg.model_name,
            used_fallback=False,
            cache_hit=False,
        )
    except Exception as exc:
        if not cfg.fallback_to_hpss:
            raise
        warn_msg = f"Demucs source separation failed ({exc}); fell back to HPSS percussive separation."
        logger.warning(warn_msg)
        if progress_callback:
            progress_callback("Demucs unavailable; using HPSS fallback", 1.0)
        return _hpss_fallback(audio, warning=warn_msg)

