"""Fetch testi sincronizzati da LRClib con strategie di fallback multiple."""

import re
from typing import Optional

import requests


LRC_LINE_RE = re.compile(r'\[(\d+):(\d+)(?:[\.:](\d+))?\]\s*(.*)')

HEADERS = {"User-Agent": "visual-lyrics-karaoke/1.0"}


def parse_lrc(lrc_text: str) -> list:
    """Parsa LRC → [(timestamp_seconds, text), ...] ordinata per tempo."""
    out = []
    for raw in lrc_text.splitlines():
        timestamps = []
        rest = raw
        while True:
            m = re.match(r'\[(\d+):(\d+)(?:[\.:](\d+))?\]', rest)
            if not m:
                break
            mins, secs, ms_str = m.groups()
            cs = int(ms_str) if ms_str else 0
            if ms_str and len(ms_str) == 3:
                frac = cs / 1000.0
            else:
                frac = cs / 100.0
            timestamps.append(int(mins) * 60 + int(secs) + frac)
            rest = rest[m.end():]
        text = rest.strip()
        if timestamps and text:
            for t in timestamps:
                out.append((t, text))
    out.sort(key=lambda x: x[0])
    return out


def _clean_name(name: str) -> str:
    """Pulisce il nome artista/canzone da decorazioni che confondono LRClib.
    Es: 'Foo (feat. Bar)' → 'Foo', 'Foo & Bar & Baz' → 'Foo'."""
    s = name
    # rimuovi parentesi (feat...), (remix...), (live), ecc.
    s = re.sub(r'\s*\([^)]*\)', '', s)
    s = re.sub(r'\s*\[[^\]]*\]', '', s)
    # rimuovi " feat. X", " ft X", " featuring X"
    s = re.sub(r'\s+(?:feat\.?|ft\.?|featuring)\s+.+$', '', s, flags=re.IGNORECASE)
    return s.strip()


def _primary_artist(name: str) -> str:
    """Estrae l'artista 'principale' da nomi tipo 'Mefjus & Camo & Krooked' → 'Mefjus'."""
    for sep in [' & ', ', ', ' x ', ' X ', ' vs ', ' vs. ', ' with ']:
        if sep in name:
            return name.split(sep)[0].strip()
    return name.strip()


def _http_get(path: str, params: dict, timeout: float = 12.0, retries: int = 1):
    """GET con retry e timeout generoso."""
    url = f"https://lrclib.net{path}"
    last_err = None
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers=HEADERS)
            if r.status_code == 404:
                return None  # nessun match (non un errore network)
            if r.ok:
                return r.json()
            last_err = f"HTTP {r.status_code}"
        except requests.exceptions.Timeout:
            last_err = "timeout"
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
    print(f"[lrclib] {path} fallito ({last_err})")
    return None


def _try_get(params: dict):
    return _http_get("/api/get", params)


def _try_search(params: dict):
    result = _http_get("/api/search", params)
    return result if isinstance(result, list) else []


def _extract_lyrics(data: dict) -> tuple:
    """Estrae (lines, synced_bool) da una risposta LRClib."""
    if not data:
        return None
    synced = data.get("syncedLyrics")
    if synced:
        return parse_lrc(synced), True
    plain = data.get("plainLyrics")
    if plain:
        return [(0.0, line) for line in plain.splitlines() if line.strip()], False
    return None


def fetch_lyrics(artist: str, title: str, duration: Optional[int] = None) -> tuple:
    """Multi-strategia:
      1. /get esatto col nome come ricevuto da Shazam
      2. /get con nomi puliti
      3. /get col solo primary artist
      4. /search con artist+title
      5. /search col solo titolo
    Restituisce (lines, source, synced) o ([], '', False).
    """
    title_clean = _clean_name(title)
    artist_clean = _clean_name(artist)
    artist_main = _primary_artist(artist_clean)

    strategies = []
    # 1: nomi originali
    strategies.append(("get esatto", "get", {"artist_name": artist, "track_name": title}))
    # 2: nomi puliti (senza feat/parentesi)
    if (artist_clean, title_clean) != (artist, title):
        strategies.append(("get pulito", "get", {"artist_name": artist_clean, "track_name": title_clean}))
    # 3: solo primary artist
    if artist_main != artist_clean:
        strategies.append(("get primary artist", "get", {"artist_name": artist_main, "track_name": title_clean}))
    # 4: search artist+title
    strategies.append(("search artist+title", "search", {"artist_name": artist_main, "track_name": title_clean}))
    # 5: search solo titolo
    strategies.append(("search solo titolo", "search", {"q": title_clean}))

    for label, kind, params in strategies:
        if duration and kind == "get":
            params = {**params, "duration": duration}

        if kind == "get":
            data = _try_get(params)
            if data:
                result = _extract_lyrics(data)
                if result:
                    lines, synced = result
                    print(f"[lrclib] OK via '{label}' -> {len(lines)} righe ({'synced' if synced else 'plain'})")
                    return lines, f"LRClib {label}", synced
        else:  # search
            results = _try_search(params)
            for r in results[:3]:  # consideriamo solo i primi 3 match
                result = _extract_lyrics(r)
                if result:
                    lines, synced = result
                    matched = f"{r.get('artistName')} - {r.get('trackName')}"
                    print(f"[lrclib] OK via '{label}' -> match: {matched} -> {len(lines)} righe ({'synced' if synced else 'plain'})")
                    return lines, f"LRClib {label}", synced

    print(f"[lrclib] tutte le strategie fallite per {artist} - {title}")
    return [], "", False
