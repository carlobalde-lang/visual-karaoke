"""
Visual Lyrics — KARAOKE edition.

Pipeline:
  1) cattura audio loopback + analisi FFT (bassi/alti/beat) per visual reattivi
  2) Windows Media Session (posizione esatta) oppure Shazam riconosce la canzone
  3) LRClib API restituisce i testi sincronizzati (formato LRC)
  4) sync engine traccia la riga corrente in tempo reale
  5) Stable Diffusion (SD-Turbo di default) genera visual basati sulla riga corrente
  6) display pygame stile karaoke: righe prima/corrente/dopo + effetti reattivi
  7) (opzionale) registrazione video .mp4 per canzone

Comandi runtime: vedi README.md (F, L, I, S, H, SPACE, frecce, ESC).
"""

import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import warnings
warnings.filterwarnings("ignore", message=".*safety checker.*")
warnings.filterwarnings("ignore", message=".*flash attention.*")

import threading
import queue
import time

from system_check import check_prerequisites

from audio_capture import audio_capture_thread
from recognizer import recognizer_thread
from video_generation import video_generation_thread
from generate import image_generation_thread
from display import display_loop
from control_panel import control_panel_thread
from settings_store import load_settings, save_settings_now


def main():
    # Ripristina le impostazioni della sessione precedente
    load_settings()

    if not check_prerequisites():
        print("[FATAL] Controlli di sistema falliti, esco.")
        return

    audio_q = queue.Queue(maxsize=8)
    image_q = queue.Queue(maxsize=2)
    video_frame_q = queue.Queue(maxsize=90)      # ~3 s di frame
    video_audio_q = queue.Queue(maxsize=4000)    # ~200 s di finestre audio da 50 ms
    stop = threading.Event()

    panel_thread = threading.Thread(target=control_panel_thread, args=(stop,), daemon=True)
    threads = [
        threading.Thread(target=audio_capture_thread, args=(audio_q, video_audio_q, stop), daemon=True),
        threading.Thread(target=recognizer_thread, args=(audio_q, stop), daemon=True),
        threading.Thread(target=image_generation_thread, args=(image_q, stop), daemon=True),
        panel_thread,
    ]
    # Il thread video NON è daemon: alla chiusura aspettiamo che salvi il file.
    video_thread = threading.Thread(target=video_generation_thread,
                                    args=(video_frame_q, video_audio_q, stop),
                                    name="video", daemon=False)
    for t in threads + [video_thread]:
        t.start()

    try:
        display_loop(image_q, video_frame_q, stop)
    finally:
        stop.set()
        save_settings_now()
        # lascia al pannello Tk il tempo di chiudersi nel suo thread
        panel_thread.join(timeout=3)
        if video_thread.is_alive():
            print("[video] attendo il salvataggio dell'ultima registrazione...")
            video_thread.join(timeout=180)
        time.sleep(0.2)


if __name__ == "__main__":
    main()
