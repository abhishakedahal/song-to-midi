/**
 * Node for Max (node.script) asynchronous HTTP IPC bridge between
 * Ableton Live / Max for Live and the local Python AI Drum Transcriber engine.
 */

const http = require("http");
const maxApi = require("max-api");

const ENGINE_HOST = process.env.DRUM_ENGINE_HOST || "127.0.0.1";
const ENGINE_PORT = parseInt(process.env.DRUM_ENGINE_PORT || "8742", 10);

const state = {
  filePath: "",
  jobId: null,
  bpm: null,
  timeSignature: [4, 4],
  subdivision: "auto",
  quantizationStrength: 1.0,
  separationBackend: "demucs",
  detectionBackend: "hybrid",
  confidenceThreshold: 0.28,
  detectGhostNotes: true,
  midiMode: "single_track",
  midiMapping: null,
  pollTimer: null,
};

function requestJson(method, path, bodyObj = null) {
  return new Promise((resolve, reject) => {
    const payload = bodyObj ? JSON.stringify(bodyObj) : null;
    const options = {
      hostname: ENGINE_HOST,
      port: ENGINE_PORT,
      path,
      method,
      headers: {
        "Content-Type": "application/json",
        ...(payload ? { "Content-Length": Buffer.byteLength(payload) } : {}),
      },
      timeout: 10000,
    };

    const req = http.request(options, (res) => {
      let data = "";
      res.on("data", (chunk) => {
        data += chunk;
      });
      res.on("end", () => {
        try {
          const parsed = data ? JSON.parse(data) : {};
          if (res.statusCode >= 400) {
            reject(new Error(parsed.detail || `HTTP ${res.statusCode}`));
          } else {
            resolve(parsed);
          }
        } catch (err) {
          reject(new Error(`Invalid JSON from engine: ${err.message}`));
        }
      });
    });

    req.on("error", (err) => {
      reject(new Error(`Cannot reach Python engine on ${ENGINE_HOST}:${ENGINE_PORT} (${err.message})`));
    });
    req.on("timeout", () => {
      req.destroy(new Error("Engine HTTP request timed out"));
    });
    if (payload) req.write(payload);
    req.end();
  });
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

function emitStatus(procState, progress, message) {
  maxApi.outlet("status", procState, progress, message);
}

maxApi.addHandler("health", async () => {
  try {
    const info = await requestJson("GET", "/health");
    maxApi.outlet("health", info.status === "ok" ? 1 : 0, info.cuda_available ? "CUDA" : "CPU");
  } catch (err) {
    maxApi.outlet("health", 0, err.message);
  }
});

maxApi.addHandler("set_file", (filePath) => {
  state.filePath = String(filePath || "").replace(/^Macintosh HD:/, "/");
  maxApi.outlet("file_selected", state.filePath);
});

maxApi.addHandler("set_bpm", (bpm) => {
  const val = parseFloat(bpm);
  state.bpm = val > 0 ? val : null;
});

maxApi.addHandler("set_ts", (tsStr) => {
  const parts = String(tsStr || "4/4").split("/").map((n) => parseInt(n, 10));
  if (parts.length === 2 && parts[0] > 0 && parts[1] > 0) {
    state.timeSignature = parts;
  }
});

maxApi.addHandler("set_subdiv", (sub) => {
  state.subdivision = String(sub || "auto");
});

maxApi.addHandler("set_strength", (val) => {
  const num = parseFloat(val);
  state.quantizationStrength = Number.isFinite(num) ? Math.max(0, Math.min(1, num)) : 1.0;
});

maxApi.addHandler("set_sep", (backend) => {
  state.separationBackend = String(backend || "demucs");
});

maxApi.addHandler("set_det", (backend) => {
  state.detectionBackend = String(backend || "hybrid");
});

maxApi.addHandler("set_ghost", (flag) => {
  state.detectGhostNotes = Boolean(Number(flag));
});

maxApi.addHandler("set_conf", (val) => {
  const num = parseFloat(val);
  if (Number.isFinite(num)) state.confidenceThreshold = Math.max(0.05, Math.min(0.95, num));
});

maxApi.addHandler("set_mode", (mode) => {
  state.midiMode = mode === "separate_tracks" || Number(mode) === 1 ? "separate_tracks" : "single_track";
});

maxApi.addHandler("analyze", async () => {
  if (!state.filePath) {
    emitStatus("error", 0.0, "Select an audio file first.");
    return;
  }

  stopPolling();
  emitStatus("loading_audio", 0.05, "Submitting audio to Python engine...");

  try {
    const res = await requestJson("POST", "/api/jobs/analyze", {
      file_path: state.filePath,
      bpm: state.bpm,
      time_signature: state.timeSignature,
      subdivision: state.subdivision,
      quantization_strength: state.quantizationStrength,
      separation_backend: state.separationBackend,
      detection_backend: state.detectionBackend,
      confidence_threshold: state.confidenceThreshold,
      detect_ghost_notes: state.detectGhostNotes,
      midi_mapping: state.midiMapping,
    });
    state.jobId = res.job_id;
    startPolling();
  } catch (err) {
    emitStatus("error", 0.0, err.message);
  }
});

function startPolling() {
  state.pollTimer = setInterval(async () => {
    if (!state.jobId) {
      stopPolling();
      return;
    }
    try {
      const st = await requestJson("GET", `/api/jobs/${state.jobId}/status`);
      emitStatus(st.state, st.progress, st.message);

      if (st.state === "completed") {
        stopPolling();
        const full = await requestJson("GET", `/api/jobs/${state.jobId}/result`);
        const grid = full.musical_grid || {};
        maxApi.outlet(
          "summary",
          grid.bpm || 120,
          `${(grid.time_signature || [4, 4])[0]}/${(grid.time_signature || [4, 4])[1]}`,
          (grid.bars || []).length,
          grid.subdivision || "1/16",
          (full.events || []).length
        );
      } else if (st.state === "error") {
        stopPolling();
      }
    } catch (err) {
      stopPolling();
      emitStatus("error", 0.0, err.message);
    }
  }, 450);
}

maxApi.addHandler("requantize", async () => {
  if (!state.jobId) {
    emitStatus("error", 0.0, "Analyse an audio file before re-quantising.");
    return;
  }
  try {
    const full = await requestJson("POST", `/api/jobs/${state.jobId}/requantize`, {
      bpm: state.bpm,
      time_signature: state.timeSignature,
      subdivision: state.subdivision,
      quantization_strength: state.quantizationStrength,
      midi_mapping: state.midiMapping,
    });
    const grid = full.musical_grid || {};
    emitStatus("completed", 1.0, `Re-quantised (${grid.subdivision}, ${Math.round(state.quantizationStrength * 100)}%)`);
    maxApi.outlet(
      "summary",
      grid.bpm || 120,
      `${(grid.time_signature || [4, 4])[0]}/${(grid.time_signature || [4, 4])[1]}`,
      (grid.bars || []).length,
      grid.subdivision || "1/16",
      (full.events || []).length
    );
  } catch (err) {
    emitStatus("error", 0.0, err.message);
  }
});

maxApi.addHandler("insert_live", async () => {
  if (!state.jobId) {
    emitStatus("error", 0.0, "No completed transcription to insert.");
    return;
  }
  try {
    emitStatus("generating_midi", 0.95, "Fetching clip notes for Ableton Live...");
    const payload = await requestJson("GET", `/api/jobs/${state.jobId}/ableton-notes?mode=${state.midiMode}`);
    maxApi.outlet("notes_payload", JSON.stringify(payload));
    emitStatus("completed", 1.0, `Sent ${payload.tracks.length} track(s) to Live API.`);
  } catch (err) {
    emitStatus("error", 0.0, err.message);
  }
});

maxApi.addHandler("export_midi", async (outputPath) => {
  if (!state.jobId) {
    emitStatus("error", 0.0, "No completed transcription to export.");
    return;
  }
  try {
    emitStatus("generating_midi", 0.95, "Writing standard MIDI file...");
    const res = await requestJson("POST", `/api/jobs/${state.jobId}/export`, {
      mode: state.midiMode,
      output_path: String(outputPath),
      midi_mapping: state.midiMapping,
    });
    emitStatus("completed", 1.0, `Exported: ${res.output_path}`);
    maxApi.outlet("exported", res.output_path);
  } catch (err) {
    emitStatus("error", 0.0, err.message);
  }
});

maxApi.addHandler("open_review_ui", () => {
  const url = `http://${ENGINE_HOST}:${ENGINE_PORT}/`;
  maxApi.outlet("review_url", url);
});

