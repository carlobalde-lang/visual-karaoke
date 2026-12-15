"""Persistenza delle impostazioni utente in user_settings.json.

Salva tutti i toggle/slider/scelte fatte durante l'uso, li ricarica all'avvio.
Salvataggio "debounced": un ritardo di 2 s dopo l'ultima modifica per evitare
di scrivere su disco ad ogni piccolo movimento di slider.
"""

import json
import threading
from pathlib import Path

SETTINGS_FILE = Path(__file__).parent / "user_settings.json"

_save_timer = None
_save_lock = threading.Lock()


def _collect_state() -> dict:
    """Raccoglie tutto lo stato da salvare."""
    from live_config import live
    from style_state import style_state
    from sync_state import sync_state

    return {
        "live": {
            "num_steps": live.num_steps,
            "img_size_text": live.img_size_text,
            "img_size_idle": live.img_size_idle,
            "crossfade_text": live.crossfade_text,
            "crossfade_idle": live.crossfade_idle,
            "idle_walk_steps": live.idle_walk_steps,
            "beat_zoom_amount": live.beat_zoom_amount,
            "beat_zoom_decay": live.beat_zoom_decay,
            "energy_pan_amount": live.energy_pan_amount,
            "bass_tint_strength": live.bass_tint_strength,
            "treble_tint_strength": live.treble_tint_strength,
            "energy_smoothing": live.energy_smoothing,
            "audio_device_key": live.audio_device_key,
            "transitions_enabled": dict(live.transitions_enabled),
            "video_resolution": getattr(live, "video_resolution", 1280),
            "video_only_with_lyrics": getattr(live, "video_only_with_lyrics", True),
            # v2 additions
            "use_image_continuity": getattr(live, "use_image_continuity", False),
            "image_continuity_strength": getattr(live, "image_continuity_strength", 0.55),
            "predictive_lookahead": getattr(live, "predictive_lookahead", 1.0),
            "word_by_word": getattr(live, "word_by_word", True),
            "long_break_threshold": live.long_break_threshold,
            # modello e LoRA: prima si perdevano al riavvio
            "current_model": live.current_model,
            "current_style_lora": live.current_style_lora,
            "lora_weight": live.lora_weight,
            "style_lora_weight": live.style_lora_weight,
            "guidance_scale": live.guidance_scale,
        },
        "style": {
            "index": style_state.index,
            "shuffle_mode": style_state.shuffle_mode,
            "custom_override": style_state.custom_override,
        },
        "sync": {
            "auto_sync_enabled": sync_state.auto_sync_enabled,
        },
    }


def _apply_state(data: dict):
    """Applica lo stato letto dal file alle variabili globali."""
    from live_config import live
    from style_state import style_state
    from sync_state import sync_state

    if "live" in data:
        d = data["live"]
        for key, value in d.items():
            if key == "video_enabled":
                continue  # la registrazione parte sempre spenta: si attiva dal pannello
            if key == "transitions_enabled" and isinstance(value, dict):
                live.transitions_enabled.update(value)
            elif hasattr(live, key) and value is not None:
                setattr(live, key, value)

    if "style" in data:
        d = data["style"]
        if "index" in d:
            style_state.index = d["index"]
        if "shuffle_mode" in d:
            style_state.shuffle_mode = d["shuffle_mode"]
        if "custom_override" in d:
            style_state.custom_override = d["custom_override"] or ""

    if "sync" in data:
        d = data["sync"]
        if "auto_sync_enabled" in d:
            sync_state.auto_sync_enabled = d["auto_sync_enabled"]


def load_settings():
    """Legge user_settings.json e applica."""
    if not SETTINGS_FILE.exists():
        return False
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        _apply_state(data)
        print(f"[settings] ripristinate impostazioni da {SETTINGS_FILE.name}")
        return True
    except Exception as e:
        print(f"[settings] errore lettura: {e}")
        return False


def save_settings_now():
    """Salva immediatamente lo stato corrente."""
    try:
        data = _collect_state()
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[settings] errore salvataggio: {e}")


def request_save(delay: float = 2.0):
    """Richiede un salvataggio debouncato. Le richieste in rapida successione
    vengono accorpate in una sola scrittura dopo `delay` secondi."""
    global _save_timer
    with _save_lock:
        if _save_timer is not None:
            _save_timer.cancel()
        _save_timer = threading.Timer(delay, save_settings_now)
        _save_timer.daemon = True
        _save_timer.start()
