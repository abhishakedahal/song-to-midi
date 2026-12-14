"""FastAPI local IPC server for Max for Live and the Transcription Review UI."""

from __future__ import annotations

import shutil
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import torch
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from engine.config import AppConfig, load_config
from engine.midi.mapping import SEPARATE_TRACK_GROUPS, get_midi_note, resolve_midi_mapping
from engine.music.quantization import time_to_beat_coordinate
from engine.pipeline import (
    TranscriptionOverrides,
    export_transcription_midi,
    requantize_result,
    transcribe_audio,
)
from engine.types import (
    DrumClass,
    DrumHit,
    MidiOutputMode,
    ProcessingState,
    Subdivision,
    TranscriptionResult,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class AnalyzeRequest(BaseModel):
    file_path: str
    bpm: float | None = None
    time_signature: tuple[int, int] | None = None
    downbeat_seconds: float | None = None
    subdivision: Subdivision | None = None
    quantization_strength: float | None = Field(default=None, ge=0.0, le=1.0)
    separation_enabled: bool | None = None
    separation_backend: str | None = None
    detection_backend: str | None = None
    confidence_threshold: float | None = Field(default=None, ge=0.05, le=0.95)
    detect_ghost_notes: bool | None = None
    midi_mapping: dict[str, int] | None = None


class RequantizeRequest(BaseModel):
    bpm: float | None = Field(default=None, gt=10.0, le=400.0)
    time_signature: tuple[int, int] | None = None
    downbeat_seconds: float | None = Field(default=None, ge=0.0)
    subdivision: Subdivision | None = None
    quantization_strength: float | None = Field(default=None, ge=0.0, le=1.0)
    midi_mapping: dict[str, int] | None = None


class EditableHit(BaseModel):
    id: str | None = None
    instrument: DrumClass
    time_seconds: float = Field(ge=0.0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    velocity: int = Field(default=100, ge=1, le=127)
    duration_seconds: float = Field(default=0.12, ge=0.02, le=4.0)
    is_ghost: bool = False


class UpdateEventsRequest(BaseModel):
    events: list[EditableHit]


class ExportMidiRequest(BaseModel):
    mode: MidiOutputMode = MidiOutputMode.SINGLE_TRACK
    output_path: str | None = None
    midi_mapping: dict[str, int] | None = None


class ExportLibraryRequest(BaseModel):
    mode: MidiOutputMode = MidiOutputMode.SINGLE_TRACK
    library_dir: str | None = None
    midi_mapping: dict[str, int] | None = None


@dataclass
class JobRecord:
    job_id: str
    file_path: str
    state: ProcessingState = ProcessingState.IDLE
    progress: float = 0.0
    message: str = "Queued"
    error: str | None = None
    result: TranscriptionResult | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)


class JobManager:
    """Thread-safe background job manager for non-blocking transcription."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._jobs: dict[str, JobRecord] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="drum_worker")
        self._upload_dir = Path(tempfile.mkdtemp(prefix="drum_transcriber_uploads_"))

    def submit_job(self, file_path: str, overrides: TranscriptionOverrides) -> JobRecord:
        job_id = uuid.uuid4().hex[:12]
        record = JobRecord(job_id=job_id, file_path=file_path, state=ProcessingState.IDLE, progress=0.0, message="Queued")
        with self._lock:
            self._jobs[job_id] = record
        self._executor.submit(self._run_job, job_id, file_path, overrides)
        return record

    def _update(self, job_id: str, state: ProcessingState, progress: float, message: str, error: str | None = None) -> None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if rec:
                rec.state = state
                rec.progress = round(float(progress), 4)
                rec.message = message
                rec.error = error
                rec.updated_at = time.time()

    def _run_job(self, job_id: str, file_path: str, overrides: TranscriptionOverrides) -> None:
        try:
            result = transcribe_audio(
                file_path=file_path,
                config=self.config,
                overrides=overrides,
                progress_callback=lambda st, prog, msg: self._update(job_id, st, prog, msg),
                job_id=job_id,
            )
            with self._lock:
                rec = self._jobs.get(job_id)
                if rec:
                    rec.result = result
                    rec.state = ProcessingState.COMPLETED
                    rec.progress = 1.0
                    rec.message = f"Completed: {len(result.events)} drum hits detected"
                    rec.updated_at = time.time()
        except Exception as exc:
            self._update(job_id, ProcessingState.ERROR, 0.0, str(exc), error=str(exc))

    def get_job(self, job_id: str) -> JobRecord:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                raise KeyError(job_id)
            return rec

    def set_result(self, job_id: str, result: TranscriptionResult) -> None:
        with self._lock:
            rec = self._jobs.get(job_id)
            if not rec:
                raise KeyError(job_id)
            rec.result = result
            rec.updated_at = time.time()

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "job_id": j.job_id,
                    "file_name": Path(j.file_path).name,
                    "state": j.state.value,
                    "progress": j.progress,
                    "message": j.message,
                    "error": j.error,
                    "created_at": j.created_at,
                }
                for j in sorted(self._jobs.values(), key=lambda x: x.created_at, reverse=True)
            ]


def create_app(config: AppConfig | None = None) -> FastAPI:
    cfg = config or load_config()
    manager = JobManager(cfg)

    app = FastAPI(
        title="AI Drum Transcriber Engine",
        description="Local audio-to-MIDI drum transcription IPC server for Ableton Live / Max for Live.",
        version="0.1.0",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.manager = manager
    app.state.config = cfg

    @app.get("/health")
    def health() -> dict[str, Any]:
        crnn_path = Path(cfg.detection.crnn_weights_path)
        if not crnn_path.is_absolute():
            crnn_path = Path(__file__).resolve().parent.parent.parent / crnn_path
        return {
            "status": "ok",
            "cuda_available": torch.cuda.is_available(),
            "crnn_weights_available": crnn_path.exists(),
            "port": cfg.server.port,
        }

    @app.get("/", response_class=HTMLResponse)
    def review_ui() -> HTMLResponse:
        index_path = STATIC_DIR / "index.html"
        if not index_path.exists():
            return HTMLResponse("<h1>AI Drum Transcriber Engine Running</h1>")
        return HTMLResponse(index_path.read_text(encoding="utf-8"))

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, Any]:
        return {"jobs": manager.list_jobs()}

    @app.post("/api/jobs/analyze")
    def analyze_local_file(req: AnalyzeRequest) -> dict[str, Any]:
        p = Path(req.file_path)
        if not p.exists() or not p.is_file():
            raise HTTPException(status_code=400, detail=f"Audio file not found: {req.file_path}")
        overrides = TranscriptionOverrides(
            bpm=req.bpm,
            time_signature=req.time_signature,
            downbeat_seconds=req.downbeat_seconds,
            subdivision=req.subdivision,
            quantization_strength=req.quantization_strength,
            separation_enabled=req.separation_enabled,
            separation_backend=req.separation_backend,
            detection_backend=req.detection_backend,
            confidence_threshold=req.confidence_threshold,
            detect_ghost_notes=req.detect_ghost_notes,
            midi_mapping=req.midi_mapping,
        )
        rec = manager.submit_job(str(p), overrides)
        return {"job_id": rec.job_id, "state": rec.state.value}

    @app.post("/api/jobs/upload")
    async def upload_and_analyze(
        file: UploadFile = File(...),
        bpm: float | None = Form(default=None),
        subdivision: str | None = Form(default=None),
        quantization_strength: float | None = Form(default=None),
        separation_backend: str | None = Form(default=None),
        detection_backend: str | None = Form(default=None),
        confidence_threshold: float | None = Form(default=None),
    ) -> dict[str, Any]:
        suffix = Path(file.filename or "audio.wav").suffix or ".wav"
        dest = manager._upload_dir / f"{uuid.uuid4().hex[:10]}{suffix}"
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        overrides = TranscriptionOverrides(
            bpm=bpm,
            subdivision=Subdivision(subdivision) if subdivision else None,
            quantization_strength=quantization_strength,
            separation_backend=separation_backend,
            detection_backend=detection_backend,
            confidence_threshold=confidence_threshold,
        )
        rec = manager.submit_job(str(dest), overrides)
        return {"job_id": rec.job_id, "state": rec.state.value}

    @app.get("/api/jobs/{job_id}/status")
    def job_status(job_id: str) -> dict[str, Any]:
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        return {
            "job_id": rec.job_id,
            "state": rec.state.value,
            "progress": rec.progress,
            "message": rec.message,
            "error": rec.error,
        }

    @app.get("/api/jobs/{job_id}/result")
    def job_result(job_id: str) -> dict[str, Any]:
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        if rec.state == ProcessingState.ERROR:
            raise HTTPException(status_code=422, detail=rec.error or "Processing failed")
        if rec.result is None:
            raise HTTPException(status_code=202, detail=f"Job is still {rec.state.value}")
        return rec.result.to_dict()

    @app.post("/api/jobs/{job_id}/requantize")
    def job_requantize(job_id: str, req: RequantizeRequest) -> dict[str, Any]:
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        if rec.result is None:
            raise HTTPException(status_code=409, detail="Transcription has not completed yet")
        updated = requantize_result(
            rec.result,
            bpm=req.bpm,
            time_signature=req.time_signature,
            downbeat_seconds=req.downbeat_seconds,
            subdivision=req.subdivision,
            quantization_strength=req.quantization_strength,
            midi_mapping=req.midi_mapping,
        )
        manager.set_result(job_id, updated)
        return updated.to_dict()

    @app.put("/api/jobs/{job_id}/events")
    def job_update_events(job_id: str, req: UpdateEventsRequest) -> dict[str, Any]:
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        if rec.result is None:
            raise HTTPException(status_code=409, detail="Transcription has not completed yet")

        new_hits = [
            DrumHit(
                id=ev.id or uuid.uuid4().hex[:10],
                instrument=ev.instrument,
                time_seconds=ev.time_seconds,
                confidence=ev.confidence,
                velocity=ev.velocity,
                duration_seconds=ev.duration_seconds,
                is_ghost=ev.is_ghost or ev.velocity < 42,
            )
            for ev in req.events
        ]
        rec.result.events = new_hits
        updated = requantize_result(rec.result)
        manager.set_result(job_id, updated)
        return updated.to_dict()

    @app.get("/api/jobs/{job_id}/ableton-notes")
    def ableton_notes(job_id: str, mode: MidiOutputMode = MidiOutputMode.SINGLE_TRACK) -> dict[str, Any]:
        """Return Ableton Live Object Model (add_new_notes) structured clip payload."""
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        if rec.result is None:
            raise HTTPException(status_code=409, detail="Transcription not ready")

        res = rec.result
        grid = res.musical_grid
        mapping = resolve_midi_mapping(res.midi_mapping)
        beats_per_bar = max(1, int(grid.time_signature[0]))
        clip_length_beats = float(max(1, len(grid.bars)) * beats_per_bar)

        def _to_lom_note(hit: DrumHit) -> dict[str, Any]:
            start_beat = max(0.0, time_to_beat_coordinate(hit.effective_time(), grid))
            dur_beats = max(0.08, min(4.0, hit.duration_seconds * (grid.bpm / 60.0)))
            return {
                "pitch": get_midi_note(hit.instrument, mapping),
                "start_time": round(start_beat, 4),
                "duration": round(dur_beats, 4),
                "velocity": int(hit.velocity),
                "mute": 0,
            }

        if mode == MidiOutputMode.SINGLE_TRACK:
            tracks = [{"name": Path(res.metadata.file_name).stem, "notes": [_to_lom_note(h) for h in res.events]}]
        else:
            tracks = []
            for group_name, group_classes in SEPARATE_TRACK_GROUPS.items():
                group_notes = [_to_lom_note(h) for h in res.events if h.instrument in group_classes]
                if group_notes:
                    tracks.append({"name": group_name, "notes": group_notes})

        return {
            "job_id": job_id,
            "bpm": grid.bpm,
            "time_signature": list(grid.time_signature),
            "subdivision": grid.subdivision.value,
            "clip_length_beats": clip_length_beats,
            "mode": mode.value,
            "tracks": tracks,
        }

    @app.post("/api/jobs/{job_id}/export")
    def export_midi(job_id: str, req: ExportMidiRequest):
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        if rec.result is None:
            raise HTTPException(status_code=409, detail="Transcription not ready")

        res = rec.result
        if req.midi_mapping:
            res.midi_mapping = resolve_midi_mapping(req.midi_mapping)

        manager._update(job_id, ProcessingState.GENERATING_MIDI, 0.95, "Generating MIDI file...")
        if req.output_path:
            out_path = export_transcription_midi(res, req.output_path, mode=req.mode, config=cfg)
            manager._update(job_id, ProcessingState.COMPLETED, 1.0, "Completed")
            return {"output_path": str(out_path.resolve()), "mode": req.mode.value}

        tmp_mid = manager._upload_dir / f"{Path(res.metadata.file_name).stem}_{req.mode.value}.mid"
        out_path = export_transcription_midi(res, tmp_mid, mode=req.mode, config=cfg)
        manager._update(job_id, ProcessingState.COMPLETED, 1.0, "Completed")
        return FileResponse(
            path=str(out_path),
            media_type="audio/midi",
            filename=out_path.name,
        )

    @app.post("/api/jobs/{job_id}/export-to-library")
    def export_to_ableton_library(job_id: str, req: ExportLibraryRequest) -> dict[str, Any]:
        """Export .mid straight into Ableton User Library for Live Lite drag-and-drop."""
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        if rec.result is None:
            raise HTTPException(status_code=409, detail="Transcription not ready")

        res = rec.result
        if req.midi_mapping:
            res.midi_mapping = resolve_midi_mapping(req.midi_mapping)

        base_dir = (
            Path(req.library_dir)
            if req.library_dir
            else Path.home() / "Documents" / "Ableton" / "User Library" / "AI Drum Transcriber"
        )
        base_dir.mkdir(parents=True, exist_ok=True)
        stem = Path(res.metadata.file_name).stem
        out_file = base_dir / f"{stem}_{req.mode.value}.mid"

        manager._update(job_id, ProcessingState.GENERATING_MIDI, 0.95, "Exporting MIDI to Ableton User Library...")
        out_path = export_transcription_midi(res, out_file, mode=req.mode, config=cfg)
        manager._update(job_id, ProcessingState.COMPLETED, 1.0, "Completed")
        return {
            "output_path": str(out_path.resolve()),
            "file_name": out_path.name,
            "mode": req.mode.value,
        }

    @app.get("/api/jobs/{job_id}/audio")
    def stream_audio(job_id: str):
        try:
            rec = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found")
        p = Path(rec.file_path)
        if not p.exists():
            raise HTTPException(status_code=404, detail="Source audio file no longer exists")
        return FileResponse(path=str(p), filename=p.name)

    return app

