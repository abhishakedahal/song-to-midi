"""Multi-genre evaluation runner on complete mixed songs (Section 11)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

import soundfile as sf

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engine.config import load_config
from engine.evaluation.metrics import evaluate_transcription
from engine.evaluation.synthetic_dataset import GENRES, generate_synthetic_song
from engine.pipeline import TranscriptionOverrides, export_transcription_midi, transcribe_audio
from engine.types import MidiOutputMode


def run_evaluation(
    separation_backend: str = "hpss",
    detection_backend: str = "hybrid",
    genres: tuple[str, ...] = GENRES,
    save_json: Path | None = None,
) -> dict:
    cfg = load_config()
    results = []

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for idx, genre in enumerate(genres):
            bpm = [128.0, 92.0, 118.0, 124.0, 146.0, 108.0, 132.0][idx % 7]
            swing = 0.65 if genre == "jazz" else (0.35 if genre == "hiphop" else 0.0)
            song = generate_synthetic_song(
                genre=genre,
                bpm=bpm,
                num_bars=8,
                seed=500 + idx,
                swing_amount=swing,
                mix_interference_level=0.35,
            )
            wav_path = tmp / f"{genre}_{int(bpm)}.wav"
            sf.write(wav_path, song.mix_stereo.T, song.sample_rate)

            t0 = time.time()
            tr = transcribe_audio(
                wav_path,
                config=cfg,
                overrides=TranscriptionOverrides(
                    separation_backend=separation_backend,
                    detection_backend=detection_backend,
                ),
            )
            midi_path = tmp / f"{genre}.mid"
            export_transcription_midi(tr, midi_path, mode=MidiOutputMode.SINGLE_TRACK, config=cfg)
            elapsed = time.time() - t0

            report = evaluate_transcription(
                ground_truth=song.ground_truth,
                predicted=tr.events,
                gt_bpm=song.bpm,
                pred_bpm=tr.musical_grid.bpm,
            )
            entry = {
                "genre": genre,
                "gt_bpm": song.bpm,
                "pred_bpm": tr.musical_grid.bpm,
                "subdivision": tr.musical_grid.subdivision.value,
                "gt_hits": len(song.ground_truth),
                "pred_hits": len(tr.events),
                "elapsed_sec": round(elapsed, 2),
                "midi_bytes": midi_path.stat().st_size,
                "metrics": report.to_dict(),
            }
            results.append(entry)
            print(
                f"[{genre:10s}] BPM={tr.musical_grid.bpm:5.1f}/{song.bpm:5.1f} | "
                f"Onset F1={report.event_f1:.3f} | Labeled F1={report.labeled_f1:.3f} | "
                f"ClassAcc={report.classification_accuracy_on_matched_onsets:.3f} | "
                f"MAE={report.onset_mae_ms:4.1f}ms | QuantAcc={report.quantized_event_accuracy:.3f}"
            )

    avg_event_f1 = sum(r["metrics"]["event_f1"] for r in results) / max(1, len(results))
    avg_labeled_f1 = sum(r["metrics"]["labeled_f1"] for r in results) / max(1, len(results))
    avg_class_acc = sum(r["metrics"]["classification_accuracy_on_matched_onsets"] for r in results) / max(1, len(results))
    summary = {
        "separation_backend": separation_backend,
        "detection_backend": detection_backend,
        "mean_event_f1": round(avg_event_f1, 4),
        "mean_labeled_f1": round(avg_labeled_f1, 4),
        "mean_classification_accuracy": round(avg_class_acc, 4),
        "genres": results,
    }
    print(
        f"\nSUMMARY ({separation_backend}/{detection_backend}): "
        f"Mean Event F1={summary['mean_event_f1']:.4f} | "
        f"Mean Labeled F1={summary['mean_labeled_f1']:.4f} | "
        f"Mean Class Acc={summary['mean_classification_accuracy']:.4f}"
    )

    if save_json:
        save_json.parent.mkdir(parents=True, exist_ok=True)
        save_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate AI Drum Transcriber across 7 genres.")
    parser.add_argument("--separation", default="hpss", choices=["demucs", "hpss", "none"])
    parser.add_argument("--detector", default="hybrid", choices=["hybrid", "crnn", "spectral"])
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    run_evaluation(separation_backend=args.separation, detection_backend=args.detector, save_json=args.out)

