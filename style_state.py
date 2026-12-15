"""Stato condiviso del preset di stile corrente — letto da generate, scritto da display."""

import random
import time

from preset_store import get_presets


class StyleState:
    index = 0
    last_change_time = 0.0       # toast col nome del preset
    custom_override = ""          # se non vuoto, usato come suffix al posto del preset
    last_prompt = ""              # ultimo prompt mandato a SD (per debug nel pannello)
    last_prompt_mode = ""         # "text" o "idle"
    shuffle_mode = False          # se True, ogni generazione pesca un preset diverso a caso
    last_used_preset_name = ""    # quale preset è stato usato per l'ultima generazione


style_state = StyleState()


def pick_active_preset() -> dict:
    """Restituisce il preset da usare per la prossima generazione.
    Tiene conto della shuffle mode."""
    presets = get_presets()
    if style_state.shuffle_mode:
        preset = random.choice(presets)
    else:
        preset = presets[style_state.index % len(presets)]
    style_state.last_used_preset_name = preset["name"]
    return preset


def current_preset() -> dict:
    presets = get_presets()
    return presets[style_state.index % len(presets)]


def effective_suffix() -> str:
    """Ritorna il suffisso di stile da usare. Custom override ha priorità.
    Se shuffle è attivo (e nessun override), prende il suffix dell'ultimo preset attivo
    scelto da pick_active_preset()."""
    custom = style_state.custom_override.strip()
    if custom:
        return custom
    presets = get_presets()
    # Se shuffle ha già scelto qualcosa per questa generazione, riusalo
    if style_state.shuffle_mode and style_state.last_used_preset_name:
        for p in presets:
            if p["name"] == style_state.last_used_preset_name:
                return p["suffix"]
    return current_preset()["suffix"]


def effective_negative(default: str) -> str:
    """Negative prompt del preset in uso (stesso criterio di effective_suffix).
    Con lo stile personalizzato si usa il default."""
    if style_state.custom_override.strip():
        return default
    presets = get_presets()
    if style_state.shuffle_mode and style_state.last_used_preset_name:
        for p in presets:
            if p["name"] == style_state.last_used_preset_name:
                return p.get("negative") or default
    return current_preset().get("negative") or default


def next_style() -> dict:
    n = len(get_presets())
    style_state.index = (style_state.index + 1) % n
    style_state.last_change_time = time.time()
    return current_preset()


def prev_style() -> dict:
    n = len(get_presets())
    style_state.index = (style_state.index - 1) % n
    style_state.last_change_time = time.time()
    return current_preset()


def set_style_by_name(name: str) -> bool:
    for i, p in enumerate(get_presets()):
        if p["name"].lower() == name.lower():
            style_state.index = i
            style_state.last_change_time = time.time()
            return True
    return False


def clamp_index_after_edit():
    """Da chiamare dopo l'eliminazione/aggiunta di preset per non sforare."""
    n = len(get_presets())
    if n == 0:
        style_state.index = 0
        return
    style_state.index = style_state.index % n
    style_state.last_change_time = time.time()


def set_custom_override(text: str):
    style_state.custom_override = text or ""
    if text:
        style_state.last_change_time = time.time()
