"""Validation tests for Max for Live patcher JSON, .amxd binary wrapper, and JS scripts."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
from pathlib import Path

M4L_DIR = Path(__file__).resolve().parent.parent / "ableton-device" / "max-for-live"


def test_maxpat_and_amxd_structure():
    maxpat_path = M4L_DIR / "AI_Drum_Transcriber.maxpat"
    amxd_path = M4L_DIR / "AI_Drum_Transcriber.amxd"

    assert maxpat_path.exists()
    assert amxd_path.exists()

    patch = json.loads(maxpat_path.read_text(encoding="utf-8"))
    assert "patcher" in patch
    assert len(patch["patcher"]["boxes"]) > 15
    assert len(patch["patcher"]["lines"]) > 15

    raw = amxd_path.read_bytes()
    assert raw.startswith(b"ampf")
    assert raw[8:12] == b"mmmm"
    ptch_idx = raw.find(b"ptch")
    assert ptch_idx > 0
    json_len = struct.unpack("<I", raw[ptch_idx + 4 : ptch_idx + 8])[0]
    embedded = json.loads(raw[ptch_idx + 8 : ptch_idx + 8 + json_len].decode("utf-8"))
    assert embedded == patch


def test_js_files_syntax_with_node():
    node_exe = shutil.which("node")
    if not node_exe:
        return
    for js_name in ("ai_drum_bridge.js", "live_midi_clip.js"):
        js_path = M4L_DIR / js_name
        assert js_path.exists()
        proc = subprocess.run([node_exe, "--check", str(js_path)], capture_output=True, text=True)
        assert proc.returncode == 0, f"Syntax error in {js_name}: {proc.stderr}"

