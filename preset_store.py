"""Persistenza dei preset di stile in un file JSON modificabile dall'utente.

Al primo avvio crea `user_presets.json` partendo dai built-in di config.STYLE_PRESETS.
Da quel momento è la fonte di verità: il pannello controlli può modificarlo, salvarlo,
aggiungere/eliminare preset. Cancellando il file si torna ai built-in.
"""

import json
import threading
from copy import deepcopy
from pathlib import Path

from config import STYLE_PRESETS as BUILTIN_PRESETS


PRESETS_FILE = Path(__file__).parent / "user_presets.json"
_lock = threading.Lock()
_presets: list = []


def _ensure_loaded():
    """Carica i preset dal file se esistono, altrimenti dai built-in."""
    global _presets
    if _presets:
        return
    if PRESETS_FILE.exists():
        try:
            with open(PRESETS_FILE, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                _presets = data
                return
        except Exception as e:
            print(f"[presets] {PRESETS_FILE.name} corrotto ({e}) — uso built-in")
    _presets = deepcopy(BUILTIN_PRESETS)
    save_to_disk()


def get_presets() -> list:
    """Lista corrente dei preset. Non mutare l'oggetto direttamente: usa replace_presets()."""
    _ensure_loaded()
    return _presets


def replace_presets(new_list: list, persist: bool = True):
    """Sostituisce atomicamente la lista dei preset e (opzionalmente) salva su disco."""
    global _presets
    with _lock:
        _presets = list(new_list)
        if persist:
            save_to_disk()


def save_to_disk():
    """Scrive la lista corrente in user_presets.json."""
    try:
        with open(PRESETS_FILE, "w", encoding="utf-8") as f:
            json.dump(_presets, f, ensure_ascii=False, indent=2)
        print(f"[presets] salvati {len(_presets)} preset in {PRESETS_FILE.name}")
    except Exception as e:
        print(f"[presets] errore salvataggio: {e}")


def reset_to_builtin():
    """Ripristina i built-in originali, sovrascrive il file."""
    replace_presets(deepcopy(BUILTIN_PRESETS), persist=True)


def update_preset(index: int, name: str, suffix: str,
                  idle_calm: list, idle_energetic: list, negative: str = ""):
    """Sostituisce in-place il preset all'indice dato. Salva su disco.
    negative vuoto = usa NEGATIVE_PROMPT di config.py."""
    _ensure_loaded()
    with _lock:
        if 0 <= index < len(_presets):
            _presets[index] = {
                "name": name,
                "suffix": suffix,
                "idle_calm": list(idle_calm),
                "idle_energetic": list(idle_energetic),
            }
            if negative:
                _presets[index]["negative"] = negative
    save_to_disk()


def add_preset(preset: dict) -> int:
    """Aggiunge un preset in fondo. Salva. Ritorna il nuovo indice."""
    _ensure_loaded()
    with _lock:
        new = {
            "name": preset.get("name", "Nuovo preset"),
            "suffix": preset.get("suffix", ""),
            "idle_calm": list(preset.get("idle_calm", [])),
            "idle_energetic": list(preset.get("idle_energetic", [])),
        }
        if preset.get("negative"):
            new["negative"] = preset["negative"]
        _presets.append(new)
        new_idx = len(_presets) - 1
    save_to_disk()
    return new_idx


def delete_preset(index: int) -> bool:
    """Elimina il preset all'indice dato. Non elimina se ne resterebbe meno di 1."""
    _ensure_loaded()
    with _lock:
        if len(_presets) <= 1:
            return False
        if 0 <= index < len(_presets):
            _presets.pop(index)
            save_to_disk()
            return True
    return False
