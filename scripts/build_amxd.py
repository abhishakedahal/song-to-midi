"""Build the Max for Live .maxpat JSON patcher and wrap it into an .amxd container."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

M4L_DIR = Path(__file__).resolve().parent.parent / "ableton-device" / "max-for-live"


def _box(
    box_id: str,
    maxclass: str,
    text: str | None = None,
    patching_rect: list[float] | None = None,
    presentation_rect: list[float] | None = None,
    numinlets: int = 1,
    numoutlets: int = 1,
    outlettype: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    b: dict[str, Any] = {
        "id": box_id,
        "maxclass": maxclass,
        "numinlets": numinlets,
        "numoutlets": numoutlets,
        "patching_rect": patching_rect or [20.0, 20.0, 120.0, 22.0],
    }
    if outlettype is not None:
        b["outlettype"] = outlettype
    if text is not None:
        b["text"] = text
    if presentation_rect is not None:
        b["presentation"] = 1
        b["presentation_rect"] = presentation_rect
    if extra:
        b.update(extra)
    return {"box": b}


def _line(src_id: str, src_out: int, dst_id: str, dst_in: int) -> dict[str, Any]:
    return {"patchline": {"source": [src_id, src_out], "destination": [dst_id, dst_in]}}


def build_maxpat() -> dict[str, Any]:
    boxes = [
        # Title & Panel
        _box(
            "obj_title",
            "live.comment",
            extra={
                "text": "AI DRUM TRANSCRIBER",
                "fontsize": 12.0,
                "fontface": 1,
                "textcolor": [1.0, 0.46, 0.30, 1.0],
                "numinlets": 1,
                "numoutlets": 0,
            },
            patching_rect=[20, 10, 180, 20],
            presentation_rect=[10, 6, 175, 20],
        ),
        _box(
            "obj_health_lbl",
            "live.comment",
            extra={"text": "Engine: checking...", "fontsize": 10.0, "numinlets": 1, "numoutlets": 0},
            patching_rect=[210, 10, 140, 18],
            presentation_rect=[190, 7, 130, 18],
        ),
        # Load Audio Button + opendialog + set_file
        _box(
            "obj_btn_file",
            "live.text",
            numinlets=1,
            numoutlets=2,
            outlettype=["", ""],
            patching_rect=[20, 45, 95, 22],
            presentation_rect=[10, 32, 95, 22],
            extra={"mode": 0, "text": "Select Audio", "texton": "Select Audio"},
        ),
        _box(
            "obj_opendialog",
            "opendialog",
            text="opendialog sound",
            numinlets=1,
            numoutlets=2,
            outlettype=["", "bang"],
            patching_rect=[20, 75, 110, 22],
        ),
        _box(
            "obj_msg_setfile",
            "message",
            text="set_file $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[20, 105, 80, 22],
        ),
        _box(
            "obj_file_lbl",
            "live.comment",
            extra={"text": "No file selected", "fontsize": 10.0, "numinlets": 1, "numoutlets": 0},
            patching_rect=[140, 45, 200, 18],
            presentation_rect=[112, 34, 210, 18],
        ),
        # Analyse Button
        _box(
            "obj_btn_analyze",
            "live.text",
            numinlets=1,
            numoutlets=2,
            outlettype=["", ""],
            patching_rect=[20, 140, 95, 26],
            presentation_rect=[10, 62, 95, 26],
            extra={
                "mode": 0,
                "text": "Analyse",
                "texton": "Analyse",
                "bgcolor": [1.0, 0.46, 0.30, 1.0],
                "textcolor": [0.1, 0.1, 0.1, 1.0],
            },
        ),
        _box(
            "obj_msg_analyze",
            "message",
            text="analyze",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[20, 175, 60, 22],
        ),
        # Progress slider & state label
        _box(
            "obj_progress",
            "live.slider",
            numinlets=1,
            numoutlets=2,
            outlettype=["", "float"],
            patching_rect=[130, 140, 160, 20],
            presentation_rect=[112, 62, 208, 18],
            extra={
                "orientation": 1,
                "parameter_enable": 0,
                "shownumber": 0,
                "showname": 0,
                "slidercolor": [1.0, 0.46, 0.30, 1.0],
            },
        ),
        _box(
            "obj_state_lbl",
            "live.comment",
            extra={"text": "idle", "fontsize": 10.0, "numinlets": 1, "numoutlets": 0},
            patching_rect=[130, 168, 220, 18],
            presentation_rect=[112, 82, 210, 18],
        ),
        # Musical Grid Controls: BPM, Time Sig, Subdivision, Quantise Strength
        _box(
            "obj_bpm",
            "live.numbox",
            numinlets=1,
            numoutlets=2,
            outlettype=["", "float"],
            patching_rect=[20, 215, 60, 18],
            presentation_rect=[10, 108, 58, 18],
            extra={
                "parameter_enable": 1,
                "saved_attribute_attributes": {
                    "valueof": {
                        "parameter_longname": "BPM",
                        "parameter_shortname": "BPM",
                        "parameter_type": 0,
                        "parameter_mmin": 40.0,
                        "parameter_mmax": 240.0,
                        "parameter_initial_enable": 1,
                        "parameter_initial": [120.0],
                        "parameter_unitstyle": 9,
                    }
                },
            },
        ),
        _box(
            "obj_msg_bpm",
            "message",
            text="set_bpm $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[20, 240, 72, 22],
        ),
        _box(
            "obj_ts_menu",
            "live.menu",
            numinlets=1,
            numoutlets=3,
            outlettype=["", "", "float"],
            patching_rect=[100, 215, 55, 18],
            presentation_rect=[74, 108, 48, 18],
            extra={
                "parameter_enable": 1,
                "saved_attribute_attributes": {
                    "valueof": {
                        "parameter_longname": "TimeSig",
                        "parameter_shortname": "Meter",
                        "parameter_type": 2,
                        "parameter_enum": ["4/4", "3/4", "6/8"],
                    }
                },
            },
        ),
        _box(
            "obj_msg_ts",
            "message",
            text="set_ts $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[100, 240, 62, 22],
        ),
        _box(
            "obj_sub_menu",
            "live.menu",
            numinlets=1,
            numoutlets=3,
            outlettype=["", "", "float"],
            patching_rect=[165, 215, 68, 18],
            presentation_rect=[128, 108, 62, 18],
            extra={
                "parameter_enable": 1,
                "saved_attribute_attributes": {
                    "valueof": {
                        "parameter_longname": "Subdivision",
                        "parameter_shortname": "Grid",
                        "parameter_type": 2,
                        "parameter_enum": ["auto", "1/4", "1/8", "1/16", "1/32", "1/8T", "1/16T"],
                    }
                },
            },
        ),
        _box(
            "obj_msg_sub",
            "message",
            text="set_subdiv $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[165, 240, 82, 22],
        ),
        _box(
            "obj_strength_menu",
            "live.menu",
            numinlets=1,
            numoutlets=3,
            outlettype=["", "", "float"],
            patching_rect=[255, 215, 68, 18],
            presentation_rect=[196, 108, 58, 18],
            extra={
                "parameter_enable": 1,
                "saved_attribute_attributes": {
                    "valueof": {
                        "parameter_longname": "Quantize",
                        "parameter_shortname": "Quant",
                        "parameter_type": 2,
                        "parameter_enum": ["1.0", "0.75", "0.5", "0.0"],
                    }
                },
            },
        ),
        _box(
            "obj_msg_strength",
            "message",
            text="set_strength $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[255, 240, 92, 22],
        ),
        # Re-Quantise button
        _box(
            "obj_btn_requant",
            "live.text",
            numinlets=1,
            numoutlets=2,
            outlettype=["", ""],
            patching_rect=[355, 215, 70, 20],
            presentation_rect=[260, 108, 60, 18],
            extra={"mode": 0, "text": "Apply Grid", "texton": "Apply Grid"},
        ),
        _box(
            "obj_msg_requant",
            "message",
            text="requantize",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[355, 240, 70, 22],
        ),
        # Separation & Ghost Notes & MIDI Mode
        _box(
            "obj_sep_menu",
            "live.menu",
            numinlets=1,
            numoutlets=3,
            outlettype=["", "", "float"],
            patching_rect=[20, 280, 80, 18],
            presentation_rect=[10, 134, 72, 18],
            extra={
                "parameter_enable": 1,
                "saved_attribute_attributes": {
                    "valueof": {
                        "parameter_longname": "Separation",
                        "parameter_shortname": "Sep",
                        "parameter_type": 2,
                        "parameter_enum": ["demucs", "hpss", "none"],
                    }
                },
            },
        ),
        _box(
            "obj_msg_sep",
            "message",
            text="set_sep $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[20, 305, 70, 22],
        ),
        _box(
            "obj_ghost_tog",
            "live.toggle",
            numinlets=1,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[110, 280, 18, 18],
            presentation_rect=[90, 134, 18, 18],
            extra={
                "parameter_enable": 1,
                "saved_attribute_attributes": {
                    "valueof": {
                        "parameter_longname": "GhostNotes",
                        "parameter_shortname": "Ghost",
                        "parameter_type": 2,
                        "parameter_enum": ["off", "on"],
                        "parameter_initial_enable": 1,
                        "parameter_initial": [1.0],
                    }
                },
            },
        ),
        _box(
            "obj_msg_ghost",
            "message",
            text="set_ghost $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[110, 305, 78, 22],
        ),
        _box(
            "obj_mode_tab",
            "live.tab",
            numinlets=1,
            numoutlets=3,
            outlettype=["", "", "float"],
            patching_rect=[200, 280, 145, 18],
            presentation_rect=[116, 134, 204, 18],
            extra={
                "num_lines_patching": 1,
                "num_lines_presentation": 1,
                "parameter_enable": 1,
                "saved_attribute_attributes": {
                    "valueof": {
                        "parameter_longname": "MidiMode",
                        "parameter_shortname": "Mode",
                        "parameter_type": 2,
                        "parameter_enum": ["Single Track", "Separate Tracks"],
                    }
                },
            },
        ),
        _box(
            "obj_msg_mode",
            "message",
            text="set_mode $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[200, 305, 80, 22],
        ),
        # Action Buttons: Insert MIDI, Export .mid, Review UI
        _box(
            "obj_btn_insert",
            "live.text",
            numinlets=1,
            numoutlets=2,
            outlettype=["", ""],
            patching_rect=[20, 345, 105, 24],
            presentation_rect=[10, 160, 102, 24],
            extra={"mode": 0, "text": "Insert MIDI Clip", "texton": "Insert MIDI Clip"},
        ),
        _box(
            "obj_msg_insert",
            "message",
            text="insert_live",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[20, 375, 75, 22],
        ),
        _box(
            "obj_btn_export",
            "live.text",
            numinlets=1,
            numoutlets=2,
            outlettype=["", ""],
            patching_rect=[135, 345, 95, 24],
            presentation_rect=[118, 160, 96, 24],
            extra={"mode": 0, "text": "Export .mid", "texton": "Export .mid"},
        ),
        _box(
            "obj_savedialog",
            "savedialog",
            text="savedialog MIDI",
            numinlets=1,
            numoutlets=2,
            outlettype=["", "bang"],
            patching_rect=[135, 375, 100, 22],
        ),
        _box(
            "obj_msg_export",
            "message",
            text="export_midi $1",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[135, 405, 96, 22],
        ),
        _box(
            "obj_btn_review",
            "live.text",
            numinlets=1,
            numoutlets=2,
            outlettype=["", ""],
            patching_rect=[245, 345, 100, 24],
            presentation_rect=[220, 160, 100, 24],
            extra={"mode": 0, "text": "Review Studio", "texton": "Review Studio"},
        ),
        _box(
            "obj_msg_review",
            "message",
            text="open_review_ui",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[245, 375, 95, 22],
        ),
        # Node.js HTTP Bridge + Route + LiveAPI JS
        _box(
            "obj_loadbang",
            "loadbang",
            numinlets=1,
            numoutlets=1,
            outlettype=["bang"],
            patching_rect=[370, 345, 60, 22],
        ),
        _box(
            "obj_msg_health",
            "message",
            text="script start, health",
            numinlets=2,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[370, 375, 110, 22],
        ),
        _box(
            "obj_node",
            "node.script",
            text="node.script ai_drum_bridge.js @autostart 1",
            numinlets=1,
            numoutlets=2,
            outlettype=["", ""],
            patching_rect=[120, 445, 240, 22],
            extra={"watch": 1},
        ),
        _box(
            "obj_route",
            "route",
            text="route notes_payload status health summary review_url",
            numinlets=1,
            numoutlets=6,
            outlettype=["", "", "", "", "", ""],
            patching_rect=[120, 480, 320, 22],
        ),
        _box(
            "obj_js_lom",
            "js",
            text="js live_midi_clip.js",
            numinlets=1,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[20, 520, 130, 22],
        ),
        _box(
            "obj_unpack_status",
            "unpack",
            text="unpack s f s",
            numinlets=1,
            numoutlets=3,
            outlettype=["", "float", ""],
            patching_rect=[170, 520, 90, 22],
        ),
        _box(
            "obj_set_state",
            "prepend",
            text="prepend set",
            numinlets=1,
            numoutlets=1,
            outlettype=[""],
            patching_rect=[170, 555, 75, 22],
        ),
        _box(
            "obj_launchbrowser",
            "launchbrowser",
            text="launchbrowser",
            numinlets=1,
            numoutlets=0,
            patching_rect=[360, 520, 90, 22],
        ),
    ]

    lines = [
        _line("obj_btn_file", 0, "obj_opendialog", 0),
        _line("obj_opendialog", 0, "obj_msg_setfile", 0),
        _line("obj_msg_setfile", 0, "obj_node", 0),
        _line("obj_btn_analyze", 0, "obj_msg_analyze", 0),
        _line("obj_msg_analyze", 0, "obj_node", 0),
        _line("obj_bpm", 0, "obj_msg_bpm", 0),
        _line("obj_msg_bpm", 0, "obj_node", 0),
        _line("obj_ts_menu", 1, "obj_msg_ts", 0),
        _line("obj_msg_ts", 0, "obj_node", 0),
        _line("obj_sub_menu", 1, "obj_msg_sub", 0),
        _line("obj_msg_sub", 0, "obj_node", 0),
        _line("obj_strength_menu", 1, "obj_msg_strength", 0),
        _line("obj_msg_strength", 0, "obj_node", 0),
        _line("obj_btn_requant", 0, "obj_msg_requant", 0),
        _line("obj_msg_requant", 0, "obj_node", 0),
        _line("obj_sep_menu", 1, "obj_msg_sep", 0),
        _line("obj_msg_sep", 0, "obj_node", 0),
        _line("obj_ghost_tog", 0, "obj_msg_ghost", 0),
        _line("obj_msg_ghost", 0, "obj_node", 0),
        _line("obj_mode_tab", 0, "obj_msg_mode", 0),
        _line("obj_msg_mode", 0, "obj_node", 0),
        _line("obj_btn_insert", 0, "obj_msg_insert", 0),
        _line("obj_msg_insert", 0, "obj_node", 0),
        _line("obj_btn_export", 0, "obj_savedialog", 0),
        _line("obj_savedialog", 0, "obj_msg_export", 0),
        _line("obj_msg_export", 0, "obj_node", 0),
        _line("obj_btn_review", 0, "obj_msg_review", 0),
        _line("obj_msg_review", 0, "obj_node", 0),
        _line("obj_loadbang", 0, "obj_msg_health", 0),
        _line("obj_msg_health", 0, "obj_node", 0),
        _line("obj_node", 0, "obj_route", 0),
        _line("obj_route", 0, "obj_js_lom", 0),
        _line("obj_route", 1, "obj_unpack_status", 0),
        _line("obj_unpack_status", 1, "obj_progress", 0),
        _line("obj_unpack_status", 2, "obj_set_state", 0),
        _line("obj_set_state", 0, "obj_state_lbl", 0),
        _line("obj_route", 4, "obj_launchbrowser", 0),
    ]

    return {
        "patcher": {
            "fileversion": 1,
            "appversion": {"major": 8, "minor": 6, "revision": 0, "architecture": "x64", "modernui": 1},
            "classnamespace": "box",
            "rect": [100.0, 100.0, 560.0, 620.0],
            "openinpresentation": 1,
            "default_fontsize": 11.0,
            "default_fontname": "Arial",
            "devicewidth": 332.0,
            "description": "AI Drum Transcriber — Audio to Editable MIDI for Ableton Live",
            "boxes": boxes,
            "lines": lines,
            "dependency_cache": [
                {"name": "ai_drum_bridge.js", "bootpath": ".", "type": "TEXT", "implicit": 1},
                {"name": "live_midi_clip.js", "bootpath": ".", "type": "TEXT", "implicit": 1},
            ],
            "autosave": 0,
        }
    }


def build_devices() -> tuple[Path, Path]:
    M4L_DIR.mkdir(parents=True, exist_ok=True)
    patch = build_maxpat()
    json_bytes = json.dumps(patch, indent=2).encode("utf-8")

    maxpat_path = M4L_DIR / "AI_Drum_Transcriber.maxpat"
    maxpat_path.write_bytes(json_bytes)

    # Cycling '74 amxd MIDI Effect ('mmmm') container wrapper
    header = (
        b"ampf"
        + struct.pack("<I", 4)
        + b"mmmm"
        + b"meta"
        + struct.pack("<I", 4)
        + struct.pack("<I", 0)
        + b"ptch"
        + struct.pack("<I", len(json_bytes))
    )
    amxd_path = M4L_DIR / "AI_Drum_Transcriber.amxd"
    amxd_path.write_bytes(header + json_bytes)
    return maxpat_path, amxd_path


if __name__ == "__main__":
    mp, am = build_devices()
    print(f"Built Max patcher: {mp} ({mp.stat().st_size} bytes)")
    print(f"Built M4L device:  {am} ({am.stat().st_size} bytes)")

