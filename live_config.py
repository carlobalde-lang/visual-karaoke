"""Parametri modificabili a runtime dal pannello controlli.

Vengono inizializzati dalle costanti di config.py e poi modificati dagli slider.
generate.py e display.py leggono SEMPRE da qui (live.*) invece che da config.*
così le modifiche prendono effetto subito.
"""

from config import (
    SD_MODEL,
    NUM_STEPS, IMG_SIZE_TEXT, IMG_SIZE_IDLE,
    CROSSFADE_TEXT, CROSSFADE_IDLE,
    IDLE_WALK_STEPS, DISPLAY_W,
    BEAT_ZOOM_AMOUNT, BEAT_ZOOM_DECAY,
    ENERGY_PAN_AMOUNT,
    BASS_TINT_STRENGTH, TREBLE_TINT_STRENGTH,
    ENERGY_SMOOTHING,
    GUIDANCE,
)


class LiveConfig:
    # ---- Modello SD ----
    current_model = SD_MODEL
    lora_weight = 1.0
    current_style_lora = "Nessuno"
    style_lora_weight = 1.0
    guidance_scale = GUIDANCE

    # ---- Qualità SD ----
    num_steps = NUM_STEPS
    img_size_text = IMG_SIZE_TEXT
    img_size_idle = IMG_SIZE_IDLE

    # ---- Video Generation Settings ----
    video_enabled: bool = False          # registra la finestra visual in videos/
    video_resolution: int = DISPLAY_W     # larghezza del video registrato (px)
    video_only_with_lyrics: bool = True   # registra solo se sono stati trovati i testi

    # ---- Tempistica karaoke ----
    crossfade_text = CROSSFADE_TEXT
    crossfade_idle = CROSSFADE_IDLE
    idle_walk_steps = IDLE_WALK_STEPS

    # ---- Effetti reattivi alla musica ----
    beat_zoom_amount = BEAT_ZOOM_AMOUNT
    beat_zoom_decay = BEAT_ZOOM_DECAY
    energy_pan_amount = ENERGY_PAN_AMOUNT
    bass_tint_strength = BASS_TINT_STRENGTH
    treble_tint_strength = TREBLE_TINT_STRENGTH
    energy_smoothing = ENERGY_SMOOTHING

    # ---- Sorgente audio ----
    audio_device_key = None

    # ---- Transizioni abilitate ----
    transitions_enabled = {
        "fade":     True,
        "slide":    False,
        "zoom":     False,
        "wipe":     False,
        "glitch":   False,
        "pixelate": False,
    }

    # ============ v2 FEATURES ============
    # Image-to-image continuity: ogni nuova immagine sul testo riusa la precedente come base
    use_image_continuity = False
    image_continuity_strength = 0.55   # 0=identica / 1=da zero (sweet spot ~0.5-0.7)

    # Predictive generation: pre-genera il prossimo prompt N secondi prima del timestamp
    predictive_lookahead = 1.0         # quanto in anticipo iniziare

    # Karaoke word-by-word: evidenzia la parola corrente invece dell'intera riga
    word_by_word = True

    # Long-line fallback: se la prossima riga di testo è oltre N secondi, vai in idle
    long_break_threshold = 10.0


live = LiveConfig()
