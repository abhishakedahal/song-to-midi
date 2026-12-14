"""Stage F (arrangement reconstruction): Bar-level pattern clustering, fill detection, and song sections."""

from __future__ import annotations

import numpy as np

from engine.types import ALL_DRUM_CLASSES, DrumHit, MusicalGrid, SongSection

_CLASS_INDEX = {cls: i for i, cls in enumerate(ALL_DRUM_CLASSES)}


def _bar_pattern_vector(
    bar_events: list[DrumHit],
    bar_start: float,
    bar_end: float,
    steps: int = 16,
) -> np.ndarray:
    """Encode a bar's drum hits into a (num_classes * steps) velocity-weighted rhythm signature."""
    vec = np.zeros((len(ALL_DRUM_CLASSES), steps), dtype=np.float32)
    dur = max(1e-4, bar_end - bar_start)
    for ev in bar_events:
        t = ev.effective_time()
        frac = np.clip((t - bar_start) / dur, 0.0, 0.9999)
        step_idx = int(frac * steps) % steps
        cls_idx = _CLASS_INDEX[ev.instrument]
        vec[cls_idx, step_idx] = max(vec[cls_idx, step_idx], ev.velocity / 127.0)
    return vec.reshape(-1)


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na < 1e-8 and nb < 1e-8:
        return 1.0
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def reconstruct_arrangement_sections(
    events: list[DrumHit],
    grid: MusicalGrid,
) -> list[SongSection]:
    """Identify recurring patterns, fills, and structural section changes across the song.

    Preserves every individual hit (never collapses the song to a single repeated loop)
    while annotating structural grooves, transitions, and drum fills.
    """
    if not grid.bars:
        return []

    bars_events: list[list[DrumHit]] = [[] for _ in grid.bars]
    for ev in events:
        t = ev.effective_time()
        assigned = False
        for bar in grid.bars:
            if bar.start_seconds <= t < bar.end_seconds:
                bars_events[bar.bar_index].append(ev)
                assigned = True
                break
        if not assigned and grid.bars and t >= grid.bars[-1].end_seconds:
            bars_events[-1].append(ev)

    vectors = [
        _bar_pattern_vector(bars_events[bar.bar_index], bar.start_seconds, bar.end_seconds)
        for bar in grid.bars
    ]
    counts = [len(be) for be in bars_events]
    median_density = float(np.median([c for c in counts if c > 0])) if any(counts) else 0.0

    # Cluster bars into distinct groove pattern IDs by cosine similarity (threshold 0.72)
    centroids: list[np.ndarray] = []
    bar_pattern_ids: list[int] = []
    for vec, cnt in zip(vectors, counts):
        if cnt == 0:
            bar_pattern_ids.append(-1)  # Breakdown / silence
            continue
        best_id = -1
        best_sim = -1.0
        for pid, centroid in enumerate(centroids):
            sim = _cosine_similarity(vec, centroid)
            if sim > best_sim:
                best_sim = sim
                best_id = pid
        if best_sim >= 0.72 and best_id >= 0:
            bar_pattern_ids.append(best_id)
            centroids[best_id] = 0.8 * centroids[best_id] + 0.2 * vec
        else:
            new_id = len(centroids)
            centroids.append(vec.copy())
            bar_pattern_ids.append(new_id)

    # Detect fill bars: noticeably higher tom/snare density or 1.45x above median density
    fill_bar_set: set[int] = set()
    for idx, be in enumerate(bars_events):
        tom_hits = sum(
            1
            for h in be
            if h.instrument.value in ("low_tom", "mid_tom", "high_tom", "crash")
        )
        if median_density > 0 and (len(be) >= median_density * 1.45 or tom_hits >= 3):
            fill_bar_set.add(idx)

    # Group contiguous bars sharing the same pattern (allowing isolated fill bar inside a section)
    sections: list[SongSection] = []
    if not bar_pattern_ids:
        return sections

    sec_start = 0
    current_pid = bar_pattern_ids[0]

    def _section_label(pid: int, density: float) -> str:
        if pid < 0:
            return "Breakdown / Silence"
        if density < max(2.0, median_density * 0.55):
            return f"Sparse Groove {chr(65 + (pid % 26))}"
        return f"Groove Pattern {chr(65 + (pid % 26))}"

    for i in range(1, len(grid.bars) + 1):
        at_end = i == len(grid.bars)
        changed = not at_end and bar_pattern_ids[i] != current_pid
        # Don't split a section over a single fill bar if the next bar returns to the same pattern
        if (
            changed
            and i in fill_bar_set
            and i + 1 < len(grid.bars)
            and bar_pattern_ids[i + 1] == current_pid
        ):
            changed = False

        if at_end or changed:
            sec_bars = grid.bars[sec_start:i]
            sec_counts = counts[sec_start:i]
            mean_dens = float(np.mean(sec_counts)) if sec_counts else 0.0
            fills = [b.bar_index for b in sec_bars if b.bar_index in fill_bar_set]
            sections.append(
                SongSection(
                    label=_section_label(current_pid, mean_dens),
                    start_bar=sec_bars[0].bar_index,
                    end_bar=sec_bars[-1].bar_index,
                    start_seconds=sec_bars[0].start_seconds,
                    end_seconds=sec_bars[-1].end_seconds,
                    pattern_id=current_pid,
                    mean_density_hits_per_bar=round(mean_dens, 2),
                    fill_bars=fills,
                )
            )
            if not at_end:
                sec_start = i
                current_pid = bar_pattern_ids[i]

    return sections

