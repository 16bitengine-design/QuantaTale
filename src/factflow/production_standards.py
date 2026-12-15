"""Narration policy shared by every QuantaTale documentary."""
from __future__ import annotations

PRODUCTION_STANDARDS = {
    "narration_engine": "Kokoro-82M",
    "default_voice": "af_heart",
    "voice_fallback": None,
    "quality_gates": [
        "verify_audio_is_kokoro_generated",
        "verify_caption_timing_and_legibility",
        "verify_scene_claim_alignment",
        "human_editorial_review_for_sensitive_episodes",
    ],
}


def validate_production_voice(spec: dict) -> str:
    """Enforce the shared Kokoro narration policy; never silently use eSpeak voice."""
    voice = str(spec.get("voice") or PRODUCTION_STANDARDS["default_voice"])
    if not voice.startswith(("af_", "am_", "bf_", "bm_")):
        raise ValueError("Narration must use a supported Kokoro voice; eSpeak is phonemization-only.")
    return voice
