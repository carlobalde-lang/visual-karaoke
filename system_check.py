"""Controlli prerequisiti all'avvio. Ritorna False solo per problemi bloccanti."""

import shutil
import sys


def check_prerequisites() -> bool:
    ok = True

    if sys.version_info[:2] < (3, 10):
        print(f"[FATAL] Serve Python 3.10+, trovato {sys.version_info[0]}.{sys.version_info[1]}.")
        ok = False

    try:
        import torch
        if torch.cuda.is_available():
            name = torch.cuda.get_device_name(0)
            vram = torch.cuda.get_device_properties(0).total_memory / 1024 ** 3
            print(f"[check] GPU: {name} ({vram:.1f} GB VRAM)")
        else:
            print("[FATAL] CUDA non disponibile: la generazione immagini richiede una GPU NVIDIA.")
            print("        Controlla i driver NVIDIA e di avere installato torch con CUDA (requirements.txt).")
            ok = False
    except ImportError:
        print("[FATAL] PyTorch non installato. Lancia start.bat o `pip install -r requirements.txt`.")
        ok = False

    if shutil.which("ffmpeg") is None:
        print("[check] ffmpeg non trovato: la registrazione video non sarà disponibile "
              "(installa con `winget install ffmpeg`).")

    if ok:
        print("[check] controlli di sistema OK.")
    return ok
