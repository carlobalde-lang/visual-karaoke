"""Riconoscimento canzone via shazamio + fetch testi sincronizzati LRClib.

Pipeline:
  1) accumula ~12s di audio dal loopback
  2) converte in WAV bytes
  3) chiama Shazam (async, async.run in thread)
  4) se identificato, cerca testi LRClib
  5) aggiorna sync_state per display + generator
"""

import asyncio
import io
import queue
import threading
import time

import numpy as np
import soundfile as sf
from shazamio import Shazam

from config import (
    SAMPLE_RATE, SHAZAM_INTERVAL_SECONDS, SHAZAM_AUDIO_SECONDS,
)
from sync_state import sync_state
from lyrics_provider import fetch_lyrics
from media_session import get_current_media_info


def numpy_to_wav_bytes(audio: np.ndarray, sr: int) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, audio.astype(np.float32), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


async def _shazam_recognize(wav_bytes: bytes) -> dict:
    shazam = Shazam()
    return await shazam.recognize(wav_bytes)


def _fetch_lyrics_in_background(artist: str, title: str, duration: int):
    sync_state.status_message = f"cerco testi per {artist} – {title}..."
    lines, source, synced = fetch_lyrics(artist, title, duration)
    if lines:
        sync_state.set_lyrics(lines, source, synced)
        sync_state.status_message = f"testi: {source} ({'synced' if synced else 'plain'}, {len(lines)} righe)"
        print(f"[lyrics] {source} — {len(lines)} righe ({'synced' if synced else 'plain'})")
        
    else:
        sync_state.set_lyrics([], "non trovati", False)
        sync_state.status_message = f"nessun testo trovato per {artist} – {title}"
        print(f"[lyrics] nessun testo trovato per {artist} - {title}")


def recognizer_thread(audio_queue: queue.Queue, stop_event: threading.Event):
    print("[shazam] thread avviato")
    samples_target = int(SHAZAM_AUDIO_SECONDS * SAMPLE_RATE)
    rolling = []         # list of np arrays
    rolling_samples = 0
    last_attempt = 0.0

    while not stop_event.is_set():
        # ---- FAST-PATH OS MEDIA SESSION ----
        try:
            os_info = asyncio.run(get_current_media_info())
        except Exception as e:
            print(f"[media_session] errore: {e}")
            os_info = None

        # Usiamo la sessione media di Windows solo se sta suonando, oppure se è in
        # pausa ma è proprio la canzone che stiamo seguendo (così il karaoke si
        # ferma con la musica). Una sessione in pausa di un'ALTRA app (es. Spotify
        # in background) non deve bloccare Shazam.
        if os_info:
            artist, title, pos, is_playing = os_info
            if not is_playing and f"{artist}|{title}" != sync_state.song_id:
                os_info = None

        if os_info:
            new_song = sync_state.set_song(artist, title, 0)
            if new_song:
                threading.Thread(
                    target=_fetch_lyrics_in_background,
                    args=(artist, title, 0),
                    daemon=True,
                ).start()
            
            sync_state.apply_os_sync(pos, is_playing)
            
            # Svuota la coda audio, ci pensa l'OS
            try:
                while True:
                    audio_queue.get_nowait()
            except queue.Empty:
                pass
                
            time.sleep(1.0)
            continue

        # Se OS sync non trova nulla, usiamo il microfono e Shazam
        
        # Fast-path Shazam: se è stato forzato e il buffer ha già audio sufficiente,
        # saltiamo l'attesa del prossimo chunk e andiamo dritti su Shazam.
        forced_now = sync_state.force_recognition_now and rolling_samples >= samples_target

        if not forced_now:
            # Path normale: aspetta nuovo chunk dalla coda audio
            try:
                chunk = audio_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            rolling.append(chunk)
            rolling_samples += len(chunk)
            # trim: tieni solo gli ultimi ~1.5x del target
            while rolling_samples > samples_target * 1.5 and len(rolling) > 1:
                rolling_samples -= len(rolling[0])
                rolling.pop(0)

            now = time.time()
            if rolling_samples < samples_target:
                continue
            # ricontrolla force flag (potrebbe essere stato appena settato)
            forced_now = sync_state.force_recognition_now
            if not forced_now and (now - last_attempt) < SHAZAM_INTERVAL_SECONDS:
                continue

        if forced_now:
            sync_state.force_recognition_now = False

        # prepara l'audio: prendi gli ultimi N campioni
        audio = np.concatenate(rolling)[-samples_target:]

        # skip se troppo silenzioso (Shazam non riconosce e sprechiamo network)
        if np.abs(audio).mean() < 0.001:
            continue

        now = time.time()
        last_attempt = now
        sync_state.recognizing = True
        sync_state.status_message = "identifico la canzone..."
        sync_state.last_recognition_time = now

        # Tempo a cui il chunk audio si è "concluso" — serve per l'auto-sync.
        # (Shazam impiegherà ~1-2s a rispondere; lo compensiamo nel calcolo).
        t_audio_end = time.time()
        try:
            wav_bytes = numpy_to_wav_bytes(audio, SAMPLE_RATE)
            result = asyncio.run(_shazam_recognize(wav_bytes))
        except Exception as e:
            print(f"[shazam] errore network: {type(e).__name__}: {e}")
            sync_state.recognizing = False
            sync_state.status_message = "errore Shazam — riprovo tra poco"
            continue
        finally:
            sync_state.recognizing = False

        track = result.get("track") if isinstance(result, dict) else None
        if not track:
            sync_state.status_message = "nessuna corrispondenza Shazam"
            print("[shazam] nessuna corrispondenza")
            continue

        title = track.get("title", "").strip()
        artist = track.get("subtitle", "").strip()
        if not (title and artist):
            continue

        # estrai offset dal match (per auto-sync): posizione nel brano dove inizia il chunk
        shazam_offset = None
        matches = result.get("matches", []) if isinstance(result, dict) else []
        if matches and isinstance(matches, list):
            off = matches[0].get("offset") if isinstance(matches[0], dict) else None
            if isinstance(off, (int, float)) and off >= 0:
                shazam_offset = float(off)

        # estrai duration da metadata se presente
        duration = 0
        for section in track.get("sections", []) or []:
            for md in section.get("metadata", []) or []:
                if md.get("title", "").lower() in ("duration", "durata"):
                    val = md.get("text", "")
                    if ":" in val:
                        try:
                            m, s = val.split(":")
                            duration = int(m) * 60 + int(s)
                        except ValueError:
                            pass

        offset_str = f"  @{shazam_offset:.1f}s" if shazam_offset is not None else ""
        print(f"[shazam] {artist} — {title}" + (f"  ({duration}s)" if duration else "") + offset_str)

        # se è una canzone nuova → aggiorna stato e cerca testi
        new_song = sync_state.set_song(artist, title, duration)
        if new_song:
            threading.Thread(
                target=_fetch_lyrics_in_background,
                args=(artist, title, duration),
                daemon=True,
            ).start()
        else:
            sync_state.status_message = f"in riproduzione: {artist} – {title}"

        # AUTO-SYNC: usa l'offset di Shazam per allineare il sync al brano,
        # sia per nuove canzoni che come drift-correction ogni 30s.
        if shazam_offset is not None:
            applied = sync_state.apply_shazam_sync(shazam_offset, t_audio_end, SHAZAM_AUDIO_SECONDS)
            if applied:
                pos = sync_state.last_auto_sync_song_pos
                print(f"[auto-sync] siamo a {pos:.1f}s nel brano")
                sync_state.status_message = (
                    f"{artist} – {title}  •  auto-sync @ {pos:.1f}s"
                )
