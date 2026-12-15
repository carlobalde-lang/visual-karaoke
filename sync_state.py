"""Stato karaoke condiviso: canzone corrente, testi LRC, posizione di sync."""

import time
import threading


class SyncState:
    """Stato della canzone che sta suonando + posizione nei testi."""

    def __init__(self):
        self.song_id = ""              # "artist|title" stringa univoca
        self.artist = ""
        self.title = ""
        self.duration = 0              # secondi (se nota)
        self.lyrics_lines = []         # [(timestamp_seconds, text), ...]
        self.lyrics_source = ""        # es. "LRClib (synced)"
        self.lyrics_synced = False     # True se abbiamo timestamp, False se plain text

        # Sincronizzazione temporale
        self.song_start_time = 0.0     # time.time() in cui assumiamo che la canzone sia partita (T=0)
        self.manual_offset = 0.0       # aggiustamento manuale via tasti freccia (secondi)
        
        self.is_playing = True         # Se True, il tempo avanza. Se False, si blocca.
        self.paused_position = 0.0     # Posizione in secondi a cui è stata messa in pausa.

        # Stato riconoscimento
        self.last_recognition_time = 0.0
        self.recognizing = False
        self.status_message = "in ascolto..."
        self.force_recognition_now = False  # se True, il recognizer ignora l'intervallo

        # Auto-sync via Shazam offset
        self.auto_sync_enabled = True
        self.last_auto_sync_time = 0.0
        self.last_auto_sync_song_pos = 0.0  # posizione nel brano all'ultima auto-sync (debug)

        # Stato download modelli
        self.download_progress = 0.0   # 0.0 a 1.0
        self.is_downloading = False
        self.download_status = ""      # Messaggio per la UI
        self.new_model_ready = False   # Flag per generate.py

        self._lock = threading.Lock()

    # -------- LETTURE --------
    def current_position_seconds(self) -> float:
        """Tempo trascorso dall'inizio (stimato) della canzone."""
        if self.song_start_time == 0.0:
            return 0.0
        if not self.is_playing:
            return self.paused_position + self.manual_offset
        return time.time() - self.song_start_time + self.manual_offset

    def current_line_index(self) -> int:
        """Indice della riga di testo che dovrebbe essere visualizzata ora.
        -1 se non ci sono testi o se siamo prima della prima riga (intro)."""
        lines = self.lyrics_lines
        if not lines:
            return -1
        pos = self.current_position_seconds()
        idx = -1
        for i, (t, _) in enumerate(lines):
            if t <= pos:
                idx = i
            else:
                break
        return idx

    def wallclock_for(self, song_t: float) -> float:
        """time.time() in cui il brano raggiungerà la posizione `song_t`
        (tenendo conto dell'offset manuale). Letto sotto lock per coerenza."""
        with self._lock:
            return self.song_start_time + song_t - self.manual_offset

    def get_line_window(self, before: int = 2, after: int = 2) -> list:
        """Ritorna [(text, is_current, is_past), ...] per la finestra attorno alla riga corrente."""
        if not self.lyrics_lines:
            return []
        idx = self.current_line_index()
        start = max(0, idx - before)
        end = min(len(self.lyrics_lines), idx + after + 1)
        result = []
        for i in range(start, end):
            text = self.lyrics_lines[i][1]
            result.append((text, i == idx, i < idx))
        return result

    def current_word_index(self) -> int:
        """Per la riga corrente, ritorna l'indice della parola che dovrebbe essere
        evidenziata adesso. Interpola i timestamp linea→parole proporzionalmente
        alla lunghezza delle parole. -1 se non disponibile."""
        if not self.lyrics_lines or not self.lyrics_synced:
            return -1
        idx = self.current_line_index()
        if idx < 0:
            return -1
        line_time, text = self.lyrics_lines[idx]
        words = text.split()
        if not words:
            return -1
        if idx + 1 < len(self.lyrics_lines):
            next_time = self.lyrics_lines[idx + 1][0]
        else:
            next_time = line_time + 3.0
        line_duration = max(0.5, next_time - line_time)

        pos = self.current_position_seconds()
        elapsed = pos - line_time
        if elapsed < 0:
            return 0
        weights = [len(w) + 1 for w in words]
        total_weight = sum(weights)
        cumulative = 0
        for i, w_weight in enumerate(weights):
            cumulative += w_weight
            word_end_t = (cumulative / total_weight) * line_duration
            if elapsed < word_end_t:
                return i
        return len(words) - 1

    # -------- SCRITTURE / CONTROLLI --------
    def set_song(self, artist: str, title: str, duration: int = 0):
        with self._lock:
            new_id = f"{artist}|{title}"
            if new_id != self.song_id:
                self.song_id = new_id
                self.artist = artist
                self.title = title
                self.duration = duration
                self.lyrics_lines = []
                self.lyrics_source = ""
                self.lyrics_synced = False
                self.song_start_time = time.time()  # stima iniziale: ora siamo all'inizio
                self.manual_offset = 0.0
                self.is_playing = True
                self.paused_position = 0.0
                return True
            return False

    def set_lyrics(self, lines: list, source: str, synced: bool):
        with self._lock:
            self.lyrics_lines = lines
            self.lyrics_source = source
            self.lyrics_synced = synced

    # I controlli manuali agiscono SOLO su manual_offset: così non vengono
    # sovrascritti dal sync del sistema operativo (ogni 1 s) né dall'auto-sync
    # Shazam (ogni 30 s). L'offset resta valido fino al cambio canzone.

    def _shift_to(self, target_t: float):
        """Sposta l'offset manuale in modo che ADESSO la posizione sia target_t
        (+10 ms, così cadiamo sicuramente DENTRO la riga e non un attimo prima)."""
        pos = self.current_position_seconds()
        with self._lock:
            self.manual_offset += target_t + 0.01 - pos

    def resync_to_current_line(self):
        """Premuto SPACE: assume che adesso siamo all'inizio della riga attualmente mostrata
        (o della prima riga, se siamo ancora nell'intro)."""
        if not self.lyrics_lines:
            return
        idx = max(0, self.current_line_index())
        self._shift_to(self.lyrics_lines[idx][0])

    def jump_line(self, delta: int):
        """Frecce su/giù: salta avanti/indietro di N righe."""
        if not self.lyrics_lines:
            return
        idx = self.current_line_index() + delta
        idx = max(0, min(idx, len(self.lyrics_lines) - 1))
        self._shift_to(self.lyrics_lines[idx][0])

    def adjust_offset(self, delta: float):
        """Frecce sinistra/destra: aggiusta il sync di +/- secondi senza saltare riga."""
        with self._lock:
            self.manual_offset += delta

    def apply_shazam_sync(self, shazam_offset: float, t_audio_end: float,
                          chunk_duration: float) -> bool:
        """Auto-sync da Shazam.

        `shazam_offset` = posizione (in secondi) nel brano corrispondente all'INIZIO
        del chunk audio che abbiamo mandato a Shazam.
        `t_audio_end` = time.time() quando il chunk audio si è concluso.
        `chunk_duration` = durata del chunk in secondi.

        Calcola song_start_time così che la posizione corrente nel brano sia coerente
        col match di Shazam. Ritorna True se applicato, False se auto-sync è disabilitato.
        """
        if not self.auto_sync_enabled:
            return False
        # Validità: offset deve essere ragionevole
        if shazam_offset < 0 or shazam_offset > 1200:  # >20 min sospetto
            return False
        song_pos_at_audio_end = shazam_offset + chunk_duration
        elapsed_since_end = time.time() - t_audio_end
        current_song_pos = song_pos_at_audio_end + elapsed_since_end
        new_start_time = time.time() - current_song_pos

        with self._lock:
            # manual_offset NON viene azzerato: le correzioni dell'utente restano
            self.song_start_time = new_start_time
            self.is_playing = True
            self.last_auto_sync_time = time.time()
            self.last_auto_sync_song_pos = current_song_pos
        return True

    def apply_os_sync(self, pos: float, is_playing: bool):
        """Applica la sincronizzazione millimetrica letta dal sistema operativo."""
        with self._lock:
            if not is_playing:
                self.is_playing = False
                self.paused_position = pos
                self.song_start_time = time.time() - pos
            else:
                self.is_playing = True
                self.song_start_time = time.time() - pos
                self.paused_position = pos

sync_state = SyncState()
