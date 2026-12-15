"""Integrazione con Windows Media Session API per catturare metadati e sync esatto."""

try:
    from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
except ImportError:
    MediaManager = None

import re

BROWSER_APPS = ("chrome", "msedge", "firefox", "opera", "brave", "vivaldi")
_NOISE_RE = re.compile(
    r"\s*[\(\[](?:[^\)\]]*\b(?:official|video|audio|lyrics?|visuali[sz]er|hd|4k|mv)\b[^\)\]]*)[\)\]]",
    re.IGNORECASE)
_CHANNEL_SUFFIX_RE = re.compile(r"(?:\s+-\s+topic|\s*vevo|\s+official)$", re.IGNORECASE)


def normalize_media_metadata(artist: str, title: str, app_id: str = "") -> tuple:
    """Ripulisce artista/titolo che arrivano da YouTube & co. nel browser.

    "Warner Music Italy" + "Morcheeba - Rome wasn't built in a day (Official Video)"
        → ("Morcheeba", "Rome wasn't built in a day")
    "Morcheeba - Topic" + "World Looking In" → ("Morcheeba", "World Looking In")
    Per le app musicali (Spotify...) cambia solo il suffisso del canale.
    """
    artist = _CHANNEL_SUFFIX_RE.sub("", (artist or "").strip()).strip()
    title = (title or "").strip()
    if any(b in (app_id or "").lower() for b in BROWSER_APPS):
        title = _NOISE_RE.sub("", title)
        title = title.split(" | ")[0].strip()
        for sep in (" - ", " – ", " — "):
            if sep in title:
                left, right = title.split(sep, 1)
                if left.strip() and right.strip():
                    artist, title = left.strip(), right.strip()
                break
    return artist, title


async def get_current_media_info():
    """
    Ritorna (artist, title, position_seconds, is_playing)
    o None se non c'è una sessione attiva.
    """
    if MediaManager is None:
        return None
    try:
        sessions = await MediaManager.request_async()
        if not sessions:
            return None
        current_session = sessions.get_current_session()
        if not current_session:
            return None

        info = await current_session.try_get_media_properties_async()
        if not info:
            return None

        app_id = getattr(current_session, "source_app_user_model_id", "") or ""
        artist, title = normalize_media_metadata(
            info.artist or info.album_artist or "", info.title or "", app_id)
        if not title:
            return None

        timeline = current_session.get_timeline_properties()
        playback_info = current_session.get_playback_info()
        is_playing = False
        if playback_info:
            # 4 = Playing, 5 = Paused
            is_playing = (playback_info.playback_status == 4)

        position = 0.0
        if timeline:
            position = timeline.position.total_seconds()
            if is_playing:
                import datetime
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                elapsed = (now_utc - timeline.last_updated_time).total_seconds()
                position += elapsed

        return (artist, title, position, is_playing)
    except Exception as e:
        print(f"[media_session] Errore: {e}")
        return None
