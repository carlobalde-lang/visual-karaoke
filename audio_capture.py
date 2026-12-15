"""Cattura audio (loopback o microfono) + analisi FFT (bassi/alti/energia/beat)."""

import threading
import queue
import time
import warnings
from collections import deque

import numpy as np
import soundcard as sc
from soundcard import SoundcardRuntimeWarning

from config import (
    SAMPLE_RATE, CHUNK_SECONDS, ANALYSIS_HOP_SEC,
    BEAT_HISTORY, BEAT_THRESHOLD, BEAT_MIN_INTERVAL,
)
from live_config import live

warnings.filterwarnings("ignore", category=SoundcardRuntimeWarning)


class MusicState:
    bass = 0.0
    treble = 0.0
    energy = 0.0
    bass_raw = 0.0
    beat_count = 0
    last_beat_time = 0.0
    current_device_label = "—"        # mostrato nel pannello


music_state = MusicState()


# -------- DEVICE HELPERS --------

def list_audio_devices() -> list:
    """Restituisce [{key, label}] per tutti i device disponibili.
    key='sp:<id>' = loopback di uno speaker. key='mc:<id>' = microfono fisico."""
    devices = []
    try:
        for sp in sc.all_speakers():
            devices.append({
                "key": f"sp:{sp.id}",
                "label": f"🔊 {sp.name} (loopback)",
            })
    except Exception as e:
        print(f"[audio] errore listando speakers: {e}")
    try:
        for mic in sc.all_microphones(include_loopback=False):
            devices.append({
                "key": f"mc:{mic.id}",
                "label": f"🎤 {mic.name}",
            })
    except Exception as e:
        print(f"[audio] errore listando microfoni: {e}")
    return devices


def _open_device(key):
    """Apre l'oggetto mic-like per il key. None = default speaker loopback."""
    if key is None:
        sp = sc.default_speaker()
        return sc.get_microphone(id=str(sp.id), include_loopback=True), f"{sp.name} (default, loopback)"
    try:
        kind, dev_id = key.split(":", 1)
        if kind == "sp":
            mic = sc.get_microphone(id=dev_id, include_loopback=True)
            return mic, f"{mic.name} (loopback)"
        else:
            mic = sc.get_microphone(id=dev_id, include_loopback=False)
            return mic, f"{mic.name} (mic)"
    except Exception as e:
        print(f"[audio] device '{key}' non disponibile ({e}), uso default")
        sp = sc.default_speaker()
        return sc.get_microphone(id=str(sp.id), include_loopback=True), f"{sp.name} (fallback)"


# -------- AUDIO CAPTURE LOOP --------

def audio_capture_thread(audio_queue: queue.Queue, video_queue: queue.Queue, stop_event: threading.Event):
    hop_samples = int(SAMPLE_RATE * ANALYSIS_HOP_SEC)
    chunk_samples = int(SAMPLE_RATE * CHUNK_SECONDS)
    freqs = np.fft.rfftfreq(hop_samples, 1.0 / SAMPLE_RATE)
    bass_mask = (freqs >= 20) & (freqs < 250)
    treble_mask = (freqs >= 2000) & (freqs < 8000)

    bass_history = deque(maxlen=BEAT_HISTORY)
    energy_history = deque(maxlen=BEAT_HISTORY)
    last_beat_time = 0.0
    transcribe_buffer = []
    buffered = 0

    # Outer loop: ripartiamo qui ogni volta che cambia il device
    while not stop_event.is_set():
        active_key = live.audio_device_key
        mic, label = _open_device(active_key)
        music_state.current_device_label = label
        print(f"[audio] catturo da: {label}")

        try:
            with mic.recorder(samplerate=SAMPLE_RATE, channels=1) as rec:
                while not stop_event.is_set():
                    # Cambio di device richiesto? esci dal recorder e ricomincia outer loop
                    if live.audio_device_key != active_key:
                        print(f"[audio] cambio device richiesto, riavvio cattura")
                        break

                    window = rec.record(numframes=hop_samples).flatten().astype(np.float32)

                    spectrum = np.abs(np.fft.rfft(window))
                    bass = float(spectrum[bass_mask].mean()) if bass_mask.any() else 0.0
                    treble = float(spectrum[treble_mask].mean()) if treble_mask.any() else 0.0
                    energy = float(np.sqrt(np.mean(window ** 2)))

                    bass_history.append(bass)
                    energy_history.append(energy)

                    recent_max_bass = max(bass_history) if bass_history else 1e-6
                    recent_max_energy = max(energy_history) if energy_history else 1e-6

                    music_state.bass_raw = bass
                    music_state.bass = bass / (recent_max_bass + 1e-6)
                    music_state.energy = energy / (recent_max_energy + 1e-6)
                    music_state.treble = min(1.0, treble / 50.0)

                    avg_bass = float(np.mean(bass_history))
                    now = time.time()
                    if (bass > BEAT_THRESHOLD * avg_bass
                            and bass > 0.5
                            and (now - last_beat_time) > BEAT_MIN_INTERVAL):
                        music_state.beat_count += 1
                        music_state.last_beat_time = now
                        last_beat_time = now

                    transcribe_buffer.append(window)
                    
                    if getattr(live, "video_enabled", False):
                        from sync_state import sync_state
                        try:
                            video_queue.put_nowait(("audio", window, sync_state.song_id))
                        except queue.Full:
                            pass
                            
                    buffered += len(window)
                    if buffered >= chunk_samples:
                        audio_queue.put(np.concatenate(transcribe_buffer))
                        transcribe_buffer = []
                        buffered = 0
        except Exception as e:
            print(f"[audio] errore recorder: {type(e).__name__}: {e}, ritento tra 2s")
            time.sleep(2.0)
