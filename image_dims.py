"""Dimensioni di generazione e negative anti-allucinazione.

I modelli producono volti/oggetti duplicati (due nasi, due bocche, soggetti
ripetuti) quando si genera molto sopra la risoluzione di addestramento, e
l'immagine quadrata stirata a 16:9 deforma ancora di più. Qui si calcolano
dimensioni nel rapporto del display, entro i limiti nativi del modello.
"""
import math
import os

# Modelli addestrati a 512 px (SD 2.1/1.5 e SDXL-Turbo distillato a 512)
_NATIVE_512_KEYS = ("sd-turbo", "sdxl-turbo", "sdxs", "lcm_dreamshaper", "stable-diffusion-v1", "v1-5")

# Oltre native * questo fattore (in area) i modelli iniziano a duplicare i soggetti
_MAX_OVERSCALE = 1.15

# Termini aggiunti a ogni negative prompt contro le anatomie sbagliate
ANATOMY_NEGATIVE = ("duplicate, cloned face, extra nose, extra mouth, extra eyes, "
                    "mutated, disfigured, extra limbs")


def native_size(model_id: str) -> int:
    """Lato (px) della risoluzione di addestramento del modello."""
    mid = (model_id or "").lower()
    if any(k in mid for k in _NATIVE_512_KEYS):
        return 512
    if "z-image" in mid:
        return 1024
    if os.path.isfile(model_id or "") or "xl" in mid:
        return 1024
    return 512


def is_native_512(model_id: str) -> bool:
    return native_size(model_id) <= 512


def _round64(v: float) -> int:
    return max(64, int(round(v / 64.0)) * 64)


def generation_dims(size: int, model_id: str, display_w: int = 1280, display_h: int = 720):
    """(width, height) multipli di 64 nel rapporto del display, con circa
    size*size pixel ma mai oltre l'area nativa del modello (+15%)."""
    native = native_size(model_id)
    area = min(size * size, (native * native) * _MAX_OVERSCALE)
    aspect = display_w / max(1, display_h)
    h = _round64(math.sqrt(area / aspect))
    w = _round64(h * aspect)
    return w, h


def with_anatomy_negative(negative: str) -> str:
    """Aggiunge i termini anti-duplicazione che mancano al negative prompt."""
    negative = (negative or "").strip().rstrip(",")
    have = {t.strip().lower() for t in negative.split(",") if t.strip()}
    extra = [t.strip() for t in ANATOMY_NEGATIVE.split(",") if t.strip().lower() not in have]
    if not extra:
        return negative
    return ", ".join([negative] + extra) if negative else ", ".join(extra)
