"""Configurable General MIDI and custom drum note mappings."""

from __future__ import annotations

from engine.types import DrumClass

DEFAULT_GM_MAPPING: dict[str, int] = {
    DrumClass.KICK.value: 36,
    DrumClass.SNARE.value: 38,
    DrumClass.CLAP.value: 39,
    DrumClass.CLOSED_HIHAT.value: 42,
    DrumClass.PEDAL_HIHAT.value: 44,
    DrumClass.OPEN_HIHAT.value: 46,
    DrumClass.LOW_TOM.value: 45,
    DrumClass.MID_TOM.value: 47,
    DrumClass.HIGH_TOM.value: 50,
    DrumClass.CRASH.value: 49,
    DrumClass.RIDE.value: 51,
    DrumClass.SHAKER.value: 70,
    DrumClass.OTHER_PERCUSSION.value: 56,
}

# Grouping used for Mode 2 (Separate Drum Tracks)
SEPARATE_TRACK_GROUPS: dict[str, tuple[DrumClass, ...]] = {
    "Kick": (DrumClass.KICK,),
    "Snare": (DrumClass.SNARE, DrumClass.CLAP),
    "Hi-Hat": (DrumClass.CLOSED_HIHAT, DrumClass.PEDAL_HIHAT, DrumClass.OPEN_HIHAT),
    "Cymbals": (DrumClass.CRASH, DrumClass.RIDE),
    "Toms": (DrumClass.LOW_TOM, DrumClass.MID_TOM, DrumClass.HIGH_TOM),
    "Percussion": (DrumClass.SHAKER, DrumClass.OTHER_PERCUSSION),
}


def resolve_midi_mapping(custom_mapping: dict[str, int] | None = None) -> dict[str, int]:
    """Merge custom note overrides with default GM drum mappings and validate 0..127 range."""
    merged = dict(DEFAULT_GM_MAPPING)
    if custom_mapping:
        for key, note in custom_mapping.items():
            key_str = key.value if isinstance(key, DrumClass) else str(key)
            note_int = int(note)
            if not 0 <= note_int <= 127:
                raise ValueError(f"MIDI note for '{key_str}' must be between 0 and 127, got {note_int}.")
            merged[key_str] = note_int
    return merged


def get_midi_note(instrument: DrumClass | str, mapping: dict[str, int]) -> int:
    """Look up MIDI pitch for a drum instrument."""
    key = instrument.value if isinstance(instrument, DrumClass) else str(instrument)
    if key in mapping:
        return int(mapping[key])
    return int(DEFAULT_GM_MAPPING.get(key, 56))

