"""Synthetic multi-genre drum + music mix generator for training and evaluation."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from engine.types import DrumClass

GENRES = ("electronic", "hiphop", "pop", "rock", "metal", "funk", "jazz")


@dataclass(slots=True)
class GroundTruthHit:
    instrument: DrumClass
    time_seconds: float
    velocity: int
    duration_seconds: float = 0.12


@dataclass(slots=True)
class SyntheticSong:
    genre: str
    bpm: float
    time_signature: tuple[int, int]
    swing: float
    mix_stereo: np.ndarray
    drums_stereo: np.ndarray
    sample_rate: int
    ground_truth: list[GroundTruthHit]


def _synth_drum_sound(
    instrument: DrumClass,
    sr: int,
    rng: np.random.Generator,
    kit_seed: float = 0.0,
) -> np.ndarray:
    """Synthesize a physically-plausible drum one-shot with kit timbral variation."""
    pitch_shift = 1.0 + 0.14 * math.sin(kit_seed * 3.1 + hash(instrument.value) % 17)

    if instrument == DrumClass.KICK:
        dur = 0.28
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        f0 = 155.0 * pitch_shift
        f1 = 46.0 * pitch_shift
        freq = f1 + (f0 - f1) * np.exp(-t * 36.0)
        phase = 2.0 * np.pi * np.cumsum(freq) / sr
        body = np.sin(phase) * np.exp(-t * 11.0)
        click = rng.normal(0, 0.25, len(t)) * np.exp(-t * 160.0)
        return np.tanh(1.5 * (body + click)).astype(np.float32)

    if instrument == DrumClass.SNARE:
        dur = 0.22
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        tone = np.sin(2.0 * np.pi * (185.0 * pitch_shift) * t) * np.exp(-t * 28.0)
        tone2 = np.sin(2.0 * np.pi * (330.0 * pitch_shift) * t) * np.exp(-t * 36.0)
        noise = rng.normal(0, 1.0, len(t))
        # High-passed snare wires
        noise_hp = np.diff(noise, prepend=0.0) * 0.7 + noise * 0.3
        wires = noise_hp * np.exp(-t * 19.0)
        return (0.55 * tone + 0.25 * tone2 + 0.65 * wires).astype(np.float32)

    if instrument == DrumClass.CLAP:
        dur = 0.20
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        noise = np.diff(rng.normal(0, 1.0, len(t)), prepend=0.0)
        env = np.zeros_like(t)
        for offset in (0.0, 0.011, 0.022):
            mask = t >= offset
            env[mask] += np.exp(-(t[mask] - offset) * 55.0)
        env += 0.45 * np.exp(-t * 14.0)
        return np.tanh(1.3 * noise * env).astype(np.float32)

    if instrument in (DrumClass.CLOSED_HIHAT, DrumClass.PEDAL_HIHAT):
        dur = 0.085 if instrument == DrumClass.CLOSED_HIHAT else 0.11
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        metallic = sum(
            np.sin(2.0 * np.pi * f * pitch_shift * t)
            for f in (3100.0, 4420.0, 5870.0, 7450.0, 9200.0)
        ) * 0.18
        noise = np.diff(np.diff(rng.normal(0, 1.0, len(t)), prepend=0.0), prepend=0.0)
        decay = 48.0 if instrument == DrumClass.CLOSED_HIHAT else 34.0
        return ((0.35 * metallic + 0.65 * noise) * np.exp(-t * decay)).astype(np.float32)

    if instrument == DrumClass.OPEN_HIHAT:
        dur = 0.45
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        metallic = sum(
            np.sin(2.0 * np.pi * f * pitch_shift * t)
            for f in (2950.0, 4210.0, 5600.0, 7200.0, 9600.0)
        ) * 0.18
        noise = np.diff(rng.normal(0, 1.0, len(t)), prepend=0.0)
        return ((0.45 * metallic + 0.55 * noise) * np.exp(-t * 7.0)).astype(np.float32)

    if instrument in (DrumClass.CRASH, DrumClass.RIDE):
        dur = 0.95 if instrument == DrumClass.CRASH else 0.70
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        freqs = (2400.0, 3550.0, 4820.0, 6190.0, 7800.0) if instrument == DrumClass.CRASH else (1850.0, 2900.0, 4120.0, 5500.0)
        metallic = sum(np.sin(2.0 * np.pi * f * pitch_shift * t) for f in freqs) * 0.16
        noise = np.diff(rng.normal(0, 1.0, len(t)), prepend=0.0)
        decay = 3.2 if instrument == DrumClass.CRASH else 4.8
        mix_ratio = 0.6 if instrument == DrumClass.CRASH else 0.35
        return (((1.0 - mix_ratio) * metallic + mix_ratio * noise) * np.exp(-t * decay)).astype(np.float32)

    if instrument in (DrumClass.LOW_TOM, DrumClass.MID_TOM, DrumClass.HIGH_TOM):
        dur = 0.30
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        base_f = {DrumClass.LOW_TOM: 85.0, DrumClass.MID_TOM: 130.0, DrumClass.HIGH_TOM: 195.0}[instrument] * pitch_shift
        freq = base_f + base_f * 0.45 * np.exp(-t * 25.0)
        phase = 2.0 * np.pi * np.cumsum(freq) / sr
        tone = np.sin(phase) * np.exp(-t * 10.5)
        stick = rng.normal(0, 0.25, len(t)) * np.exp(-t * 95.0)
        return (0.88 * tone + 0.12 * stick).astype(np.float32)

    if instrument == DrumClass.SHAKER:
        dur = 0.10
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        noise = np.diff(rng.normal(0, 1.0, len(t)), prepend=0.0)
        env = np.sin(np.pi * t / dur) ** 1.4
        return (0.7 * noise * env).astype(np.float32)

    # OTHER_PERCUSSION (cowbell / woodblock-like perc)
    dur = 0.16
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    tone = (
        np.sin(2.0 * np.pi * (540.0 * pitch_shift) * t)
        + 0.7 * np.sin(2.0 * np.pi * (815.0 * pitch_shift) * t)
    ) * np.exp(-t * 22.0)
    return (0.55 * tone).astype(np.float32)


def _add_audio_at(buf: np.ndarray, sample: np.ndarray, start_idx: int, gain: float) -> None:
    if start_idx >= len(buf) or start_idx + len(sample) <= 0:
        return
    src_s = max(0, -start_idx)
    dst_s = max(0, start_idx)
    count = min(len(sample) - src_s, len(buf) - dst_s)
    if count > 0:
        buf[dst_s : dst_s + count] += sample[src_s : src_s + count] * gain


def _generate_genre_bar_events(
    genre: str,
    bar_idx: int,
    num_bars: int,
    beats_per_bar: int,
    rng: np.random.Generator,
) -> list[tuple[DrumClass, float, int]]:
    """Return list of (instrument, beat_offset_in_bar, velocity) for a bar in a given genre."""
    events: list[tuple[DrumClass, float, int]] = []
    is_fill_bar = (bar_idx % 4 == 3) or (bar_idx == num_bars - 1)
    is_section_b = (bar_idx // 4) % 2 == 1

    if bar_idx % 4 == 0:
        events.append((DrumClass.CRASH, 0.0, int(rng.integers(95, 120))))

    if genre == "electronic":
        for b in range(beats_per_bar):
            events.append((DrumClass.KICK, float(b), int(rng.integers(108, 125))))
            events.append((DrumClass.CLOSED_HIHAT, b + 0.5, int(rng.integers(75, 98))))
            if b in (1, 3):
                events.append((DrumClass.CLAP, float(b), int(rng.integers(96, 118))))
                if is_section_b:
                    events.append((DrumClass.SNARE, float(b), int(rng.integers(82, 102))))
            if is_section_b:
                events.append((DrumClass.CLOSED_HIHAT, b + 0.25, int(rng.integers(48, 72))))
                events.append((DrumClass.SHAKER, b + 0.75, int(rng.integers(45, 68))))
        if is_fill_bar:
            events.append((DrumClass.OPEN_HIHAT, 3.5, 98))
            events.append((DrumClass.SNARE, 3.75, 90))

    elif genre == "hiphop":
        kicks = [0.0, 0.75, 2.5] if not is_section_b else [0.0, 1.5, 2.25, 2.75]
        for k in kicks:
            events.append((DrumClass.KICK, k, int(rng.integers(100, 122))))
        for b in (1.0, 3.0):
            events.append((DrumClass.SNARE, b, int(rng.integers(95, 118))))
        events.append((DrumClass.SNARE, 1.75, int(rng.integers(26, 38))))  # ghost note
        for step in range(8):
            cls = DrumClass.OPEN_HIHAT if (step == 7 and is_fill_bar) else DrumClass.CLOSED_HIHAT
            events.append((cls, step * 0.5, int(rng.integers(62, 92))))

    elif genre == "pop":
        for k in (0.0, 1.5, 2.0):
            events.append((DrumClass.KICK, k, int(rng.integers(98, 118))))
        for s in (1.0, 3.0):
            events.append((DrumClass.SNARE, s, int(rng.integers(94, 115))))
        for step in range(8):
            events.append((DrumClass.CLOSED_HIHAT, step * 0.5, int(rng.integers(68, 95))))
        if is_section_b:
            events.append((DrumClass.SHAKER, 0.25, 55))
            events.append((DrumClass.SHAKER, 2.25, 55))

    elif genre == "rock":
        for k in (0.0, 2.0, 2.5):
            events.append((DrumClass.KICK, k, int(rng.integers(100, 120))))
        for s in (1.0, 3.0):
            events.append((DrumClass.SNARE, s, int(rng.integers(102, 122))))
        cymbal = DrumClass.RIDE if is_section_b else DrumClass.CLOSED_HIHAT
        for step in range(8):
            events.append((cymbal, step * 0.5, int(rng.integers(72, 98))))
        if is_fill_bar:
            events.append((DrumClass.HIGH_TOM, 3.0, 102))
            events.append((DrumClass.MID_TOM, 3.25, 104))
            events.append((DrumClass.LOW_TOM, 3.5, 108))
            events.append((DrumClass.LOW_TOM, 3.75, 112))

    elif genre == "metal":
        for step in range(16 if is_section_b else 8):
            events.append((DrumClass.KICK, step * (0.25 if is_section_b else 0.5), int(rng.integers(105, 126))))
        for s in (1.0, 3.0):
            events.append((DrumClass.SNARE, s, int(rng.integers(110, 126))))
        for step in range(8):
            events.append((DrumClass.RIDE if is_section_b else DrumClass.OPEN_HIHAT, step * 0.5, int(rng.integers(85, 112))))
        if is_fill_bar:
            events.append((DrumClass.SNARE, 3.25, 112))
            events.append((DrumClass.MID_TOM, 3.5, 110))
            events.append((DrumClass.LOW_TOM, 3.75, 116))

    elif genre == "funk":
        for k in (0.0, 0.75, 2.5, 3.25):
            events.append((DrumClass.KICK, k, int(rng.integers(95, 116))))
        events.append((DrumClass.SNARE, 1.0, 112))
        events.append((DrumClass.SNARE, 3.0, 110))
        events.append((DrumClass.SNARE, 1.5, 32))   # ghost
        events.append((DrumClass.SNARE, 2.25, 30))  # ghost
        for step in range(16):
            if step % 2 == 0 or rng.random() < 0.45:
                events.append((DrumClass.CLOSED_HIHAT, step * 0.25, int(rng.integers(58, 92))))
        events.append((DrumClass.OPEN_HIHAT, 3.5, 88))

    else:  # jazz (swing / triplet ride + feather kick + hihat pedal on 2 & 4)
        for b in range(beats_per_bar):
            events.append((DrumClass.RIDE, float(b), int(rng.integers(78, 98))))
            if b in (1, 3):
                events.append((DrumClass.RIDE, b + 2.0 / 3.0, int(rng.integers(68, 86))))
                events.append((DrumClass.PEDAL_HIHAT, float(b), int(rng.integers(62, 82))))
        events.append((DrumClass.KICK, 0.0, int(rng.integers(52, 74))))
        events.append((DrumClass.KICK, 2.0, int(rng.integers(48, 70))))
        events.append((DrumClass.SNARE, 1.0 + 2.0 / 3.0, int(rng.integers(38, 65))))

    return events


def generate_synthetic_song(
    genre: str = "rock",
    bpm: float = 120.0,
    num_bars: int = 8,
    time_signature: tuple[int, int] = (4, 4),
    sample_rate: int = 44100,
    seed: int = 42,
    swing_amount: float = 0.0,
    mix_interference_level: float = 0.35,
    timing_jitter_sec: float = 0.004,
) -> SyntheticSong:
    """Synthesize a multi-genre song (isolated drum stem + full music mix) with exact ground truth."""
    rng = np.random.default_rng(seed)
    beats_per_bar = time_signature[0]
    beat_dur = 60.0 / bpm
    total_dur = num_bars * beats_per_bar * beat_dur + 0.6
    n_samples = int(math.ceil(total_dur * sample_rate))

    drums_l = np.zeros(n_samples, dtype=np.float32)
    drums_r = np.zeros(n_samples, dtype=np.float32)
    gt: list[GroundTruthHit] = []

    kit_cache = {
        cls: _synth_drum_sound(cls, sample_rate, rng, kit_seed=float(seed))
        for cls in DrumClass
    }
    pan_map = {
        DrumClass.KICK: 0.0,
        DrumClass.SNARE: 0.0,
        DrumClass.CLAP: 0.08,
        DrumClass.CLOSED_HIHAT: -0.25,
        DrumClass.PEDAL_HIHAT: -0.25,
        DrumClass.OPEN_HIHAT: -0.28,
        DrumClass.LOW_TOM: 0.35,
        DrumClass.MID_TOM: 0.12,
        DrumClass.HIGH_TOM: -0.15,
        DrumClass.CRASH: -0.4,
        DrumClass.RIDE: 0.38,
        DrumClass.SHAKER: 0.3,
        DrumClass.OTHER_PERCUSSION: -0.2,
    }

    for bar_idx in range(num_bars):
        bar_events = _generate_genre_bar_events(genre, bar_idx, num_bars, beats_per_bar, rng)
        for cls, beat_off, vel in bar_events:
            # Apply swing to eighth off-beats when requested
            frac = beat_off - math.floor(beat_off)
            if swing_amount > 0.0 and abs(frac - 0.5) < 0.05:
                beat_off = math.floor(beat_off) + 0.5 + swing_amount * 0.1667

            jitter = float(rng.normal(0.0, timing_jitter_sec)) if timing_jitter_sec > 0 else 0.0
            t_sec = max(0.02, (bar_idx * beats_per_bar + beat_off) * beat_dur + jitter)
            sample_idx = int(round(t_sec * sample_rate))
            gain = (vel / 127.0) ** 1.15 * 0.85

            pan = pan_map[cls]
            l_gain = gain * math.cos((pan + 1.0) * math.pi / 4.0)
            r_gain = gain * math.sin((pan + 1.0) * math.pi / 4.0)
            one_shot = kit_cache[cls]
            _add_audio_at(drums_l, one_shot, sample_idx, l_gain)
            _add_audio_at(drums_r, one_shot, sample_idx, r_gain)
            gt.append(
                GroundTruthHit(
                    instrument=cls,
                    time_seconds=round(t_sec, 5),
                    velocity=vel,
                    duration_seconds=round(len(one_shot) / sample_rate, 3),
                )
            )

    drums_stereo = np.stack([drums_l, drums_r], axis=0)
    drums_stereo = np.tanh(drums_stereo * 1.1).astype(np.float32)

    # Add realistic melodic/harmonic backing (bass + pad chords + vocal-like formant) for mix tests
    t = np.linspace(0, n_samples / sample_rate, n_samples, endpoint=False, dtype=np.float32)
    bass_freqs = np.where(((t / beat_dur).astype(int) % 4) < 2, 55.0, 73.42)
    bass_phase = 2.0 * np.pi * np.cumsum(bass_freqs) / sample_rate
    bass = (0.45 * np.sin(bass_phase) + 0.15 * np.sin(2.0 * bass_phase)).astype(np.float32)
    chords = (
        0.16 * np.sin(2.0 * np.pi * 220.0 * t)
        + 0.14 * np.sin(2.0 * np.pi * 277.18 * t)
        + 0.12 * np.sin(2.0 * np.pi * 329.63 * t)
        + 0.10 * np.sin(2.0 * np.pi * 660.0 * t * (1.0 + 0.004 * np.sin(2.0 * np.pi * 5.0 * t)))
    ).astype(np.float32)

    backing = (bass + chords) * mix_interference_level
    mix_stereo = np.stack([drums_stereo[0] + backing, drums_stereo[1] + backing], axis=0)
    peak = float(np.max(np.abs(mix_stereo)))
    if peak > 0.95:
        mix_stereo = (mix_stereo / peak * 0.92).astype(np.float32)

    gt.sort(key=lambda h: (h.time_seconds, h.instrument.value))
    return SyntheticSong(
        genre=genre,
        bpm=bpm,
        time_signature=time_signature,
        swing=swing_amount,
        mix_stereo=mix_stereo,
        drums_stereo=drums_stereo,
        sample_rate=sample_rate,
        ground_truth=gt,
    )

