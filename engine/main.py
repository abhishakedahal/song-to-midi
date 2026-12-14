"""CLI entrypoint for standalone transcription and local IPC server execution."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from engine.config import load_config
from engine.pipeline import TranscriptionOverrides, export_transcription_midi, transcribe_audio
from engine.types import MidiOutputMode, Subdivision


def _parse_time_signature(value: str) -> tuple[int, int]:
    parts = value.strip().split("/")
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("Time signature must be in NUM/DEN format, e.g. 4/4")
    return int(parts[0]), int(parts[1])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ai-drum-transcriber",
        description="AI-powered drum transcription engine for Ableton Live.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    t_parser = subparsers.add_parser("transcribe", help="Transcribe an audio file to MIDI.")
    t_parser.add_argument("audio_path", help="Path to WAV, MP3, or AIFF file.")
    t_parser.add_argument("-o", "--output", required=True, help="Output .mid file path.")
    t_parser.add_argument(
        "--mode",
        choices=[m.value for m in MidiOutputMode],
        default=MidiOutputMode.SINGLE_TRACK.value,
        help="MIDI output mode: single_track (Drum Rack) or separate_tracks.",
    )
    t_parser.add_argument("--bpm", type=float, default=None, help="Manual BPM override.")
    t_parser.add_argument("--time-signature", type=_parse_time_signature, default=None)
    t_parser.add_argument(
        "--subdivision",
        choices=[s.value for s in Subdivision],
        default=None,
        help="Rhythmic subdivision override.",
    )
    t_parser.add_argument(
        "--quantize",
        type=float,
        default=None,
        help="Quantisation strength from 0.0 to 1.0 (e.g., 1.0, 0.75, 0.5, 0.0).",
    )
    t_parser.add_argument(
        "--separation",
        choices=["demucs", "hpss", "none"],
        default=None,
        help="Source separation backend.",
    )
    t_parser.add_argument(
        "--detector",
        choices=["hybrid", "crnn", "spectral"],
        default=None,
        help="Drum classification backend.",
    )
    t_parser.add_argument("--json-report", default=None, help="Optional path to save JSON report.")

    s_parser = subparsers.add_parser("serve", help="Start local FastAPI IPC server.")
    s_parser.add_argument("--host", default=None)
    s_parser.add_argument("--port", type=int, default=None)

    args = parser.parse_args(argv)
    cfg = load_config()

    if args.command == "transcribe":
        overrides = TranscriptionOverrides(
            bpm=args.bpm,
            time_signature=args.time_signature,
            subdivision=Subdivision(args.subdivision) if args.subdivision else None,
            quantization_strength=args.quantize,
            separation_backend=args.separation,
            detection_backend=args.detector,
        )
        result = transcribe_audio(
            args.audio_path,
            config=cfg,
            overrides=overrides,
            progress_callback=lambda st, p, msg: print(f"[{int(p * 100):3d}%] {st.value}: {msg}"),
        )
        out_mid = export_transcription_midi(
            result,
            args.output,
            mode=MidiOutputMode(args.mode),
            config=cfg,
        )
        print(
            f"Done: {len(result.events)} drum hits | "
            f"{result.musical_grid.bpm} BPM | "
            f"{result.musical_grid.time_signature[0]}/{result.musical_grid.time_signature[1]} | "
            f"subdivision={result.musical_grid.subdivision.value} | "
            f"bars={len(result.musical_grid.bars)} -> {out_mid}"
        )
        if args.json_report:
            Path(args.json_report).write_text(
                json.dumps(result.to_dict(), indent=2),
                encoding="utf-8",
            )
        return 0

    if args.command == "serve":
        import uvicorn
        from engine.api.server import create_app

        host = args.host or cfg.server.host
        port = args.port or cfg.server.port
        uvicorn.run(create_app(cfg), host=host, port=port, log_level="info")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

