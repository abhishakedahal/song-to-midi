/**
 * Max for Live (js) Live Object Model (LOM) MIDI clip writer.
 * Receives `notes_payload <json>` from ai_drum_bridge.js and creates
 * editable MIDI clips inside Ableton Live (Live 11+/12 add_new_notes with Live 10 fallback).
 */

autowatch = 1;
inlets = 1;
outlets = 1;

var syncTempo = 0;

function set_sync_tempo(v) {
    syncTempo = v ? 1 : 0;
}

function writeNotesToClip(clip, notes) {
    // Live 11+ / Live 12 dictionary Notes API
    try {
        var noteDict = new Dict();
        noteDict.parse(JSON.stringify({ notes: notes }));
        clip.call("add_new_notes", noteDict);
        return true;
    } catch (e) {
        // Legacy Live 10 fallback: set_notes / notes <count> / note ... / done
        try {
            clip.call("set_notes");
            clip.call("notes", notes.length);
            for (var i = 0; i < notes.length; i++) {
                var n = notes[i];
                clip.call("note", n.pitch, n.start_time, n.duration, n.velocity, n.mute ? 1 : 0);
            }
            clip.call("done");
            return true;
        } catch (legacyErr) {
            post("AI Drum Transcriber LOM error: " + legacyErr + "\n");
            return false;
        }
    }
}

function createClipInSlot(slotPath, clipName, clipLengthBeats, notes) {
    var slot = new LiveAPI(slotPath);
    if (!slot || slot.id == 0) {
        post("AI Drum Transcriber: Invalid clip slot path " + slotPath + "\n");
        return false;
    }
    if (Number(slot.get("has_clip")) === 1) {
        slot.call("delete_clip");
    }
    slot.call("create_clip", clipLengthBeats);

    var clip = new LiveAPI(slotPath + " clip");
    if (!clip || clip.id == 0) {
        post("AI Drum Transcriber: Failed to acquire created clip at " + slotPath + "\n");
        return false;
    }
    clip.set("name", clipName);
    clip.set("loop_start", 0.0);
    clip.set("loop_end", clipLengthBeats);
    return writeNotesToClip(clip, notes);
}

function findFirstEmptySlotIndex(trackPath) {
    var track = new LiveAPI(trackPath);
    var slotCount = track.getcount("clip_slots");
    for (var i = 0; i < slotCount; i++) {
        var slot = new LiveAPI(trackPath + " clip_slots " + i);
        if (Number(slot.get("has_clip")) === 0) {
            return i;
        }
    }
    return 0;
}

function notes_payload(jsonStr) {
    var payload;
    try {
        payload = JSON.parse(jsonStr);
    } catch (err) {
        outlet(0, "lom_error", "Invalid notes JSON: " + err.message);
        return;
    }

    var song = new LiveAPI("live_set");
    if (syncTempo && payload.bpm) {
        song.set("tempo", Number(payload.bpm));
    }

    var tracks = payload.tracks || [];
    var clipLen = Math.max(4.0, Number(payload.clip_length_beats || 16.0));

    if (payload.mode === "single_track") {
        // Prefer the track hosting this Max for Live device if it's a MIDI track
        var targetTrackPath = "live_set view selected_track";
        var deviceParent = new LiveAPI("this_device canonical_parent");
        if (deviceParent && Number(deviceParent.get("has_midi_input")) === 1) {
            targetTrackPath = "this_device canonical_parent";
        }
        var slotIdx = findFirstEmptySlotIndex(targetTrackPath);
        var trackInfo = tracks[0] || { name: "AI Drums", notes: [] };
        var ok = createClipInSlot(targetTrackPath + " clip_slots " + slotIdx, trackInfo.name, clipLen, trackInfo.notes);
        outlet(0, ok ? "lom_ok" : "lom_error", ok ? "Created MIDI clip in slot " + (slotIdx + 1) : "Clip creation failed");
        return;
    }

    // Separate Drum Tracks mode: create one MIDI track per non-empty drum group
    var created = 0;
    for (var t = 0; t < tracks.length; t++) {
        var grp = tracks[t];
        song.call("create_midi_track", -1);
        var trackCount = song.getcount("tracks");
        var newTrackPath = "live_set tracks " + (trackCount - 1);
        var trk = new LiveAPI(newTrackPath);
        trk.set("name", "Drums - " + grp.name);
        if (createClipInSlot(newTrackPath + " clip_slots 0", grp.name, clipLen, grp.notes)) {
            created++;
        }
    }
    outlet(0, created > 0 ? "lom_ok" : "lom_error", "Created " + created + " separate drum MIDI tracks");
}

