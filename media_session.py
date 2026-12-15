"""Integrazione con Windows Media Session API per catturare metadati e sync esatto."""

import asyncio
try:
    from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as MediaManager
except ImportError:
    MediaManager = None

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

        artist = info.artist or info.album_artist or ""
        title = info.title or ""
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
