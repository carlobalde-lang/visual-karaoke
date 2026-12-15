"""Tutti i parametri tunabili del programma — modificali qui senza toccare la logica."""

# ============== AUDIO ==============
SAMPLE_RATE = 16000
CHUNK_SECONDS = 4.0            # finestra audio accumulata
ANALYSIS_HOP_SEC = 0.05        # finestra dell'analisi FFT (50 ms = ~20 update/sec)

# Beat detection
BEAT_HISTORY = 30              # ~1.5 s di storia bassi per la media
BEAT_THRESHOLD = 1.6           # bass > soglia * media recente → beat
BEAT_MIN_INTERVAL = 0.25       # secondi minimi tra due beat


# ============== KARAOKE: SHAZAM + LRCLIB ==============
SHAZAM_INTERVAL_SECONDS = 30.0   # ogni quanti secondi tentiamo di identificare (anche se è la stessa)
SHAZAM_AUDIO_SECONDS = 12.0      # quanto audio mandiamo a Shazam (12 s è il sweet spot)


# ============== STABLE DIFFUSION ==============
# Scegli il modello:
#  - "stabilityai/sd-turbo"    → ~3 GB VRAM, veloce, qualità media ← attivo
#  - "stabilityai/sdxl-turbo"  → ~6.5 GB VRAM, più lento ma qualità superiore
SD_MODEL = "stabilityai/sd-turbo"

IMG_SIZE_TEXT = 512                  # SDXL-Turbo è addestrato anche a 512, ma puoi provare 1024 se la GPU regge
IMG_SIZE_IDLE = 320                  # 256 = ultra fluido / 320 = bilanciato / 384 = lento

# Step di denoising:
#  1 → massima velocità
#  2 → ~1.7× più lento, immagini un po' più rifinite ← consigliato
#  3-4 → marginale, sopra non guadagna molto
NUM_STEPS = 2

GUIDANCE = 1.5                       # Con SDXL-Turbo usiamo un minimo di guidance (1.5-2.0) per attivare i negative prompt
# Usato se il preset non ha un suo "negative". Esclude le persone perché i modelli
# veloci (SD-Turbo) fanno volti deformi; i preset che le prevedono hanno il proprio.
NEGATIVE_PROMPT = ("blurry, low quality, jpeg artifacts, deformed, distorted, bad anatomy, "
                   "watermark, text, signature, logo, ugly, noisy, portrait, face, person, human")
IDLE_WALK_STEPS = 24


# ============== DISPLAY ==============
DISPLAY_W = 1280
DISPLAY_H = 720
START_FULLSCREEN = False
CROSSFADE_TEXT = 1.5                # dissolvenza in modalità testo
CROSSFADE_IDLE = 0.25               # dissolvenza in modalità idle (morphing fluido)

# Effetti visuali reattivi alla musica
BEAT_ZOOM_AMOUNT = 0.08             # 8 % di zoom-in sul beat
BEAT_ZOOM_DECAY = 5.0               # quanto velocemente decade lo zoom
ENERGY_PAN_AMOUNT = 30              # pan max in pixel modulato dall'energia
BASS_TINT_STRENGTH = 35             # max intensità tint caldo (0-255)
TREBLE_TINT_STRENGTH = 25           # max intensità tint freddo (0-255)
ENERGY_SMOOTHING = 0.85             # 0-1, più alto = più smooth (meno reattivo)

# Overlay testo karaoke
FONT_SIZE = 36                       # font riga corrente (grande)
FONT_SIZE_SMALL = 22                 # font righe prima/dopo
LYRIC_LINES_BEFORE = 2               # quante righe precedenti mostrare
LYRIC_LINES_AFTER = 3                # quante righe seguenti mostrare
LYRIC_HIGHLIGHT_COLOR = (255, 240, 130)  # giallo per la riga corrente
LYRIC_PAST_COLOR = (140, 140, 160)        # grigio per righe già passate
LYRIC_FUTURE_COLOR = (210, 210, 220)      # bianco-azzurro per righe future
LYRIC_BOX_ALPHA = 130                 # opacità box sfondo testi (0-255)
MANUAL_OFFSET_STEP = 0.5              # secondi di aggiustamento per ogni pressione di ←/→


# ============== MODIFICATORI DI MOOD (in base alla musica) ==============
# Questi vengono applicati IN AGGIUNTA al suffisso del preset corrente.
ENERGY_MOOD_LOW = "calm serene mood"
ENERGY_MOOD_HIGH = "dynamic energetic composition"
BASS_MOOD = "dramatic deep contrast"
TREBLE_MOOD = "sparkling highlights"


# ============== PRESET DI STILE (premi S per cambiarli) ==============
# I preset built-in stanno in default_presets.json. Al primo avvio vengono copiati
# in user_presets.json, che poi è quello modificabile dal pannello.
# Ogni preset: name, suffix (aggiunto al testo cantato), idle_calm / idle_energetic
# (prompt per la modalità idle) e opzionale negative (sostituisce NEGATIVE_PROMPT).
import json as _json
from pathlib import Path as _Path

with open(_Path(__file__).parent / "default_presets.json", encoding="utf-8") as _f:
    STYLE_PRESETS = _json.load(_f)
