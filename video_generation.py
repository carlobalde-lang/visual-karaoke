"""Registrazione video della finestra visual + audio, un file .mp4 per canzone.

Come funziona:
  - display.py mette in `frame_queue` tuple (timestamp, bytes RGB) a ~30 fps
  - audio_capture.py mette in `audio_queue` tuple (timestamp, finestra numpy)
  - qui i frame vengono passati direttamente a un processo ffmpeg via pipe
    (niente JPEG temporanei su disco) e l'audio scritto in un WAV.
  - frame e audio sono posizionati in base al loro timestamp rispetto all'inizio
    della registrazione: se dei frame vengono persi, l'ultimo frame viene
    ripetuto; se manca audio, viene inserito silenzio. Così audio e video
    restano allineati.
  - l'inizio/fine registrazione dipende SOLO da sync_state.song_id (la canzone
    corrente), non dagli elementi in coda: niente più file spezzati quando
    cambia canzone.
"""

import queue
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from config import SAMPLE_RATE, DISPLAY_W, DISPLAY_H
from live_config import live
from sync_state import sync_state

FPS = 30
MIN_RECORDING_SECONDS = 3.0      # registrazioni più corte vengono scartate
AUDIO_SYNC_TOLERANCE = 0.1       # secondi di jitter tollerati prima di correggere l'audio
OUTPUT_DIR = Path(__file__).parent / "videos"


def clamp_video_width(value) -> int:
    try:
        w = int(value)
    except (TypeError, ValueError):
        w = DISPLAY_W
    return max(640, min(1920, w)) // 2 * 2


def _safe_filename(text: str, max_len: int = 80) -> str:
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", text).strip()
    text = re.sub(r"\s+", " ", text)
    return text[:max_len].rstrip(" .") or "canzone"


def cleanup_stale_temp_dirs(output_dir: Path = OUTPUT_DIR):
    """Elimina le cartelle tmp_* lasciate da registrazioni interrotte (crash, chiusura forzata)."""
    if not output_dir.exists():
        return
    for d in output_dir.glob("tmp_*"):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            print(f"[video] rimossa cartella temporanea orfana: {d.name}")


class _Recording:
    def __init__(self, ffmpeg: str, song_id: str, label: str):
        self.ffmpeg = ffmpeg
        self.song_id = song_id
        self.label = label
        self.t0 = time.time()
        self.temp_dir = OUTPUT_DIR / f"tmp_{int(self.t0 * 1000)}"
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.video_path = self.temp_dir / "video.mp4"
        self.audio_path = self.temp_dir / "audio.wav"
        self.frames_written = 0
        self.samples_written = 0
        self.last_frame = None
        self.failed = False

        out_w = clamp_video_width(getattr(live, "video_resolution", DISPLAY_W))
        cmd = [
            ffmpeg, "-y", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{DISPLAY_W}x{DISPLAY_H}", "-r", str(FPS),
            "-i", "-",
        ]
        if out_w != DISPLAY_W:
            cmd += ["-vf", f"scale={out_w}:-2"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                str(self.video_path)]
        self._log = open(self.temp_dir / "ffmpeg.log", "wb")
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=self._log)
        self.audio = sf.SoundFile(str(self.audio_path), "w", SAMPLE_RATE, 1, "PCM_16")
        print(f"[video] registrazione avviata: {label}")

    # ---- frame ----
    def _write(self, data: bytes):
        try:
            self.proc.stdin.write(data)
            self.frames_written += 1
        except (BrokenPipeError, OSError, ValueError) as e:
            if not self.failed:
                print(f"[video] ffmpeg non accetta più frame ({e}), vedi {self.temp_dir / 'ffmpeg.log'}")
            self.failed = True

    def add_frame(self, ts: float, data: bytes):
        if self.failed or ts < self.t0:
            return
        target = int((ts - self.t0) * FPS)
        if target < self.frames_written:
            return  # siamo in anticipo, salta questo frame
        filler = self.last_frame if self.last_frame is not None else data
        while self.frames_written < target and not self.failed:
            self._write(filler)   # riempi i buchi per restare a tempo
        self._write(data)
        self.last_frame = data

    # ---- audio ----
    def add_audio(self, ts_end: float, window: np.ndarray):
        if self.failed:
            return
        window = np.asarray(window, dtype=np.float32).reshape(-1)
        start_idx = int(round((ts_end - self.t0) * SAMPLE_RATE)) - len(window)
        tol = int(AUDIO_SYNC_TOLERANCE * SAMPLE_RATE)
        if start_idx > self.samples_written + tol:
            gap = start_idx - self.samples_written
            self.audio.write(np.zeros(gap, dtype=np.float32))
            self.samples_written += gap
        elif start_idx < self.samples_written - tol:
            skip = self.samples_written - start_idx
            window = window[skip:]
        if len(window):
            self.audio.write(window)
            self.samples_written += len(window)

    # ---- fine ----
    def finish(self):
        duration = self.frames_written / FPS
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=120)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.failed = True
        self._log.close()
        self.audio.close()

        try:
            if self.failed or self.proc.returncode != 0:
                print(f"[video] ffmpeg ha fallito per {self.label} (codice {self.proc.returncode})")
                return None
            if duration < MIN_RECORDING_SECONDS:
                print(f"[video] registrazione troppo corta ({duration:.1f}s), scartata")
                return None

            stamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(self.t0))
            output = OUTPUT_DIR / f"video_{stamp}_{_safe_filename(self.label)}.mp4"
            if self.samples_written > 0:
                mux = [self.ffmpeg, "-y", "-loglevel", "error",
                       "-i", str(self.video_path), "-i", str(self.audio_path),
                       "-c:v", "copy", "-c:a", "aac", "-shortest", str(output)]
                result = subprocess.run(mux, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                if result.returncode != 0:
                    print(f"[video] mux audio fallito: {result.stderr.decode(errors='ignore')[-300:]}")
                    return None
            else:
                shutil.move(str(self.video_path), str(output))
            print(f"[video] salvato {output.name} ({duration:.0f}s)")
            return output
        finally:
            shutil.rmtree(self.temp_dir, ignore_errors=True)


def video_generation_thread(frame_queue: queue.Queue, audio_queue: queue.Queue,
                            stop_event: threading.Event):
    """Thread di registrazione. Finisce e salva il video in corso quando stop_event
    viene settato: main.py fa join() su questo thread prima di uscire."""
    OUTPUT_DIR.mkdir(exist_ok=True)
    cleanup_stale_temp_dirs()
    ffmpeg = shutil.which("ffmpeg")
    warned_missing = False
    rec = None

    def drain(q):
        items = []
        try:
            while True:
                items.append(q.get_nowait())
        except queue.Empty:
            pass
        return items

    while True:
        stopping = stop_event.is_set()
        enabled = bool(getattr(live, "video_enabled", False))

        if enabled and not ffmpeg:
            if not warned_missing:
                print("[video] ffmpeg non trovato nel PATH: registrazione disattivata. "
                      "Installa ffmpeg (es. `winget install ffmpeg`) e riavvia.")
                sync_state.status_message = "registrazione video: ffmpeg non trovato"
                warned_missing = True
            live.video_enabled = False
            enabled = False

        song_id = sync_state.song_id
        # Solo canzoni con testi trovati: video YouTube senza musica/testi
        # (gameplay, vlog...) non vengono registrati.
        has_lyrics = bool(sync_state.lyrics_lines)
        need_lyrics = getattr(live, "video_only_with_lyrics", True)
        want = enabled and bool(song_id) and (has_lyrics or not need_lyrics) and not stopping

        # scrivi ciò che è in coda PRIMA di chiudere/cambiare registrazione
        frames = drain(frame_queue)
        audios = drain(audio_queue)
        if rec is not None:
            for ts, data in frames:
                rec.add_frame(ts, data)
            for ts, window in audios:
                rec.add_audio(ts, window)

        # (i testi della canzone in corso non spariscono: se want diventa False
        #  per la stessa canzone è solo perché la registrazione è stata spenta)
        if rec is not None and (not want or rec.song_id != song_id):
            rec.finish()
            rec = None

        if stopping:
            break

        if want and rec is None:
            label = f"{sync_state.artist} - {sync_state.title}".strip(" -")
            try:
                rec = _Recording(ffmpeg, song_id, label or song_id)
            except Exception as e:
                print(f"[video] impossibile avviare la registrazione: {e}")
                live.video_enabled = False

        if not frames and not audios:
            time.sleep(0.02)
