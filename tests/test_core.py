"""Test della logica pura (niente GPU/audio). Lancia con:  python -m unittest discover tests"""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from generation_mode import determine_generation_mode  # noqa: E402
from lyrics_provider import parse_lrc, _clean_name, _primary_artist  # noqa: E402
from sync_state import SyncState  # noqa: E402

LYRICS = [(10.0, "uno"), (15.0, "due"), (20.0, "tre"), (40.0, "quattro")]


class ParseLrcTest(unittest.TestCase):
    def test_basic_and_multi_timestamps(self):
        lines = parse_lrc("[00:12.50]ciao\n[01:02.123][00:01.00]rit\n[ar:Artist]\n[00:05.00]")
        self.assertEqual(lines, [(1.0, "rit"), (12.5, "ciao"), (62.123, "rit")])

    def test_name_cleaning(self):
        self.assertEqual(_clean_name("Song (feat. X) [Remix]"), "Song")
        self.assertEqual(_clean_name("Artist ft. Other"), "Artist")
        self.assertEqual(_primary_artist("Mefjus & Camo & Krooked"), "Mefjus")


class GenerationModeTest(unittest.TestCase):
    def mode(self, pos, generated=(), lookahead=1.0, long_break=10.0):
        return determine_generation_mode(LYRICS, True, pos, set(generated), lookahead, long_break)

    def test_idle_without_synced_lyrics(self):
        self.assertEqual(determine_generation_mode(LYRICS, False, 12, set(), 1, 10)[0], "IDLE")
        self.assertEqual(determine_generation_mode([], True, 12, set(), 1, 10)[0], "IDLE")

    def test_intro_is_idle_until_lookahead(self):
        self.assertEqual(self.mode(5.0)[0], "IDLE")
        self.assertEqual(self.mode(9.5), ("NEW_TEXT", (0, 10.0, "uno")))

    def test_mid_song_join_skips_past_lines(self):
        # sync salta a 21s: va generata SOLO la riga corrente, non le 2 precedenti
        self.assertEqual(self.mode(21.0), ("NEW_TEXT", (2, 20.0, "tre")))

    def test_continuous_then_next_line_in_lookahead(self):
        self.assertEqual(self.mode(16.0, generated={1})[0], "CONTINUOUS_TEXT")
        self.assertEqual(self.mode(19.5, generated={1}), ("NEW_TEXT", (2, 20.0, "tre")))

    def test_long_break_goes_idle(self):
        self.assertEqual(self.mode(25.0, generated={2})[0], "IDLE")


class SyncStateTest(unittest.TestCase):
    def make(self, pos):
        s = SyncState()
        s.set_song("a", "b")
        s.set_lyrics(list(LYRICS), "test", True)
        s.song_start_time = time.time() - pos
        return s

    def test_intro_has_no_current_line(self):
        self.assertEqual(self.make(3.0).current_line_index(), -1)
        self.assertEqual(self.make(16.0).current_line_index(), 1)

    def test_manual_controls_survive_os_sync(self):
        s = self.make(16.0)
        s.jump_line(+1)                      # ↓: vai a "tre"
        self.assertEqual(s.current_line_index(), 2)
        s.apply_os_sync(16.0, True)          # il sync dell'OS (ogni 1 s) non deve annullarlo
        self.assertEqual(s.current_line_index(), 2)

    def test_space_resync_survives_shazam_sync(self):
        s = self.make(17.0)
        s.resync_to_current_line()           # SPACE: ora siamo a 15.0
        self.assertAlmostEqual(s.current_position_seconds(), 15.0, delta=0.05)
        s.apply_shazam_sync(5.0, time.time(), 12.0)   # Shazam dice 17s
        self.assertAlmostEqual(s.current_position_seconds(), 15.0, delta=0.05)

    def test_new_song_resets_offset(self):
        s = self.make(16.0)
        s.adjust_offset(2.0)
        s.set_song("c", "d")
        self.assertEqual(s.manual_offset, 0.0)


class MediaMetadataTest(unittest.TestCase):
    def test_youtube_titles(self):
        from media_session import normalize_media_metadata as n
        self.assertEqual(n("Warner Music Italy", "Morcheeba - Rome wasn't built in a day (Official Video)", "chrome"),
                         ("Morcheeba", "Rome wasn't built in a day"))
        self.assertEqual(n("Morcheeba - Topic", "World Looking In", "msedge"), ("Morcheeba", "World Looking In"))
        self.assertEqual(n("Mudda", "New Trackmania update | BTC Practice", "chrome"),
                         ("Mudda", "New Trackmania update"))

    def test_music_apps_keep_title(self):
        from media_session import normalize_media_metadata as n
        self.assertEqual(n("The Beatles", "Let It Be - Remastered 2009", "Spotify.exe"),
                         ("The Beatles", "Let It Be - Remastered 2009"))


class PresetsTest(unittest.TestCase):
    def test_default_presets_are_valid_and_short(self):
        import json
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "default_presets.json")
        presets = json.load(open(path, encoding="utf-8"))
        self.assertGreater(len(presets), 0)
        names = set()
        for p in presets:
            self.assertTrue(p["name"] and p["name"] not in names)
            names.add(p["name"])
            self.assertTrue(p["idle_calm"] and p["idle_energetic"])
            # CLIP legge max 77 token: il suffisso deve lasciare spazio a testo e mood
            self.assertLessEqual(len(p["suffix"].split()), 30, p["name"])


if __name__ == "__main__":
    unittest.main()


def test_generation_dims_respect_native_and_aspect():
    from image_dims import generation_dims, native_size
    assert native_size("stabilityai/sd-turbo") == 512
    assert native_size("Tongyi-MAI/Z-Image-Turbo") == 1024
    # SD-Turbo: anche chiedendo 768 non si supera l'area nativa (no soggetti duplicati)
    w, h = generation_dims(768, "stabilityai/sd-turbo")
    assert w * h <= 512 * 512 * 1.15 and w > h and w % 64 == 0 and h % 64 == 0
    # SDXL: 768 richiesto -> area simile, rapporto 16:9 circa
    w, h = generation_dims(768, "RunDiffusion/Juggernaut-XL-Lightning")
    assert abs(w / h - 16 / 9) < 0.1


def test_anatomy_negative_added_once():
    from image_dims import with_anatomy_negative
    neg = with_anatomy_negative("blurry, extra limbs")
    assert neg.startswith("blurry, extra limbs")
    assert neg.count("extra limbs") == 1 and "extra nose" in neg
    assert with_anatomy_negative(neg) == neg


def test_video_recording_starts_off():
    import settings_store
    from live_config import live
    assert "video_enabled" not in settings_store._collect_state().get("live", {})
    live.video_enabled = False
    settings_store._apply_state({"live": {"video_enabled": True}})
    assert live.video_enabled is False
