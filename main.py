"""
Visual Lyrics — KARAOKE edition.

Pipeline:
  1) cattura audio loopback + analisi FFT (bassi/alti/beat) per visual reattivi
  2) shazamio riconosce la canzone dall'audio
  3) LRClib API restituisce i testi sincronizzati (formato LRC)
  4) sync engine traccia la riga corrente in tempo reale
  5) SD-Turbo genera visual basati sulla riga corrente
  6) display pygame stile karaoke: righe prima/corrente/dopo + effetti reattivi

Comandi runtime:
  F     fullscreen
  L     testo on/off
  I     info on/off
  S     prossimo stile (Shift+S = precedente)
  H     help
  SPACE re-sync: "ora siamo all'inizio della riga in alto"
  ←/→   aggiusta sync di -/+ 0.5s
  ESC   esce
"""

import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import warnings
warnings.filterwarnings("ignore", message=".*safety checker.*")
warnings.filterwarnings("ignore", message=".*flash attention.*")

import threading
import queue
import time

import torch

# New imports for integration
from system_check import check_prerequisites
from event_bus import event_bus

from audio_capture import audio_capture_thread
from recognizer import recognizer_thread
from video_generation import video_generation_thread
from generate import image_generation_thread
from display import display_loop
from control_panel import control_panel_thread
from settings_store import load_settings, save_settings_now


def main():
    # Load previous session settings
    load_settings()

    # Run system prerequisite checks
    if not check_prerequisites():
        print("[FATAL] System checks failed – aborting.")
        event_bus.publish("app_abort", {"reason": "system_check_failed"})
        return
    event_bus.publish("system_ready")

    if not torch.cuda.is_available():
        print("ATTENZIONE: CUDA non disponibile, sarà lentissimo.")
        event_bus.publish("cuda_missing")
    else:
        event_bus.publish("cuda_available")

    audio_q = queue.Queue(maxsize=8)
    image_q = queue.Queue(maxsize=2)
    video_q = queue.Queue(maxsize=300)
    stop = threading.Event()

    threads = [
        threading.Thread(target=audio_capture_thread, args=(audio_q, video_q, stop), daemon=True),
        threading.Thread(target=recognizer_thread, args=(audio_q, stop), daemon=True),
        threading.Thread(target=image_generation_thread, args=(image_q, stop), daemon=True),
        threading.Thread(target=control_panel_thread, args=(stop,), daemon=True),
        threading.Thread(target=video_generation_thread, args=(video_q, stop), daemon=True),
    ]
    for t in threads:
        t.start()
    event_bus.publish("threads_started", {"count": len(threads)})

    try:
        display_loop(image_q, video_q, stop)
    finally:
        stop.set()
        # Save settings before shutdown
        save_settings_now()
        event_bus.publish("app_stopped")
        time.sleep(0.5)


if __name__ == "__main__":
    main()
