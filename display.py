"""Display pygame con visual reattivi + overlay testi karaoke + comandi sync."""

import queue
import threading
import time
import math

import pygame
from PIL import Image

from config import (
    DISPLAY_W, DISPLAY_H, START_FULLSCREEN,
    CROSSFADE_TEXT,
    FONT_SIZE, FONT_SIZE_SMALL,
    LYRIC_LINES_BEFORE, LYRIC_LINES_AFTER,
    LYRIC_HIGHLIGHT_COLOR, LYRIC_PAST_COLOR, LYRIC_FUTURE_COLOR,
    LYRIC_BOX_ALPHA, MANUAL_OFFSET_STEP,
)
from live_config import live
from audio_capture import music_state
from style_state import next_style, prev_style, current_preset, style_state
from sync_state import sync_state
from control_panel import ui_flags


HELP_TEXT = [
    "F        fullscreen",
    "L        testo on/off",
    "I        info on/off",
    "S        prossimo stile",
    "shift+S  stile precedente",
    "SPACE    re-sync alla riga corrente",
    "← / →    sync ±0.5 s",
    "↑ / ↓    salta riga ±",
    "H        help on/off",
    "ESC      esci",
]

STYLE_TOAST_SECONDS = 2.0


# ============== TRANSIZIONI ==============

def _pick_transition() -> tuple:
    """Sceglie una transizione fra quelle abilitate. Ritorna (nome, params)."""
    import random
    enabled = [k for k, v in live.transitions_enabled.items() if v]
    if not enabled:
        return "fade", {}
    kind = random.choice(enabled)
    params = {}
    if kind == "slide":
        params["dir"] = random.choice(["left", "right", "up", "down"])
    elif kind == "wipe":
        params["dir"] = random.choice(["left", "right", "up", "down"])
    return kind, params


def _draw_transition(screen, prev_z, curr_z, t, ox, oy, kind, params):
    """Renderizza la transizione tra prev_z e curr_z al tempo t [0..1]."""
    if kind == "fade":
        screen.blit(prev_z, (-ox, -oy))
        curr_z.set_alpha(int(t * 255))
        screen.blit(curr_z, (-ox, -oy))
        curr_z.set_alpha(255)

    elif kind == "slide":
        d = params.get("dir", "right")
        if d == "right":
            screen.blit(prev_z, (-ox - int(t * DISPLAY_W), -oy))
            screen.blit(curr_z, (-ox + DISPLAY_W - int(t * DISPLAY_W), -oy))
        elif d == "left":
            screen.blit(prev_z, (-ox + int(t * DISPLAY_W), -oy))
            screen.blit(curr_z, (-ox - DISPLAY_W + int(t * DISPLAY_W), -oy))
        elif d == "down":
            screen.blit(prev_z, (-ox, -oy - int(t * DISPLAY_H)))
            screen.blit(curr_z, (-ox, -oy + DISPLAY_H - int(t * DISPLAY_H)))
        elif d == "up":
            screen.blit(prev_z, (-ox, -oy + int(t * DISPLAY_H)))
            screen.blit(curr_z, (-ox, -oy - DISPLAY_H + int(t * DISPLAY_H)))

    elif kind == "zoom":
        screen.blit(prev_z, (-ox, -oy))
        if t > 0.02:
            scale = max(0.02, t)
            w = max(1, int(curr_z.get_width() * scale))
            h = max(1, int(curr_z.get_height() * scale))
            zoomed = pygame.transform.smoothscale(curr_z, (w, h))
            zoomed.set_alpha(int(t * 255))
            cx = DISPLAY_W // 2
            cy = DISPLAY_H // 2
            screen.blit(zoomed, (cx - w // 2, cy - h // 2))

    elif kind == "wipe":
        screen.blit(prev_z, (-ox, -oy))
        d = params.get("dir", "right")
        if d == "right":
            wipe_x = int(t * DISPLAY_W)
            screen.set_clip(pygame.Rect(0, 0, wipe_x, DISPLAY_H))
        elif d == "left":
            wipe_x = int(t * DISPLAY_W)
            screen.set_clip(pygame.Rect(DISPLAY_W - wipe_x, 0, wipe_x, DISPLAY_H))
        elif d == "down":
            wipe_y = int(t * DISPLAY_H)
            screen.set_clip(pygame.Rect(0, 0, DISPLAY_W, wipe_y))
        elif d == "up":
            wipe_y = int(t * DISPLAY_H)
            screen.set_clip(pygame.Rect(0, DISPLAY_H - wipe_y, DISPLAY_W, wipe_y))
        screen.blit(curr_z, (-ox, -oy))
        screen.set_clip(None)

    elif kind == "glitch":
        screen.blit(prev_z, (-ox, -oy))
        block = 28
        for y in range(0, DISPLAY_H, block):
            for x in range(0, DISPLAY_W, block):
                # hash deterministico per posizione → stesso "reveal time" ogni frame
                h = ((x * 73856093) ^ (y * 19349663)) & 0xFFFF
                if (h / 0xFFFF) < t:
                    screen.set_clip(pygame.Rect(x, y, block, block))
                    screen.blit(curr_z, (-ox, -oy))
        screen.set_clip(None)

    elif kind == "pixelate":
        # ramp: 0→0.5 pixelazione cresce, 0.5→1 torna nitida; crossfade in parallelo
        pix_t = 1.0 - abs(t - 0.5) * 2.0
        block = max(2, int(2 + 36 * pix_t))
        pw = max(1, prev_z.get_width() // block)
        ph = max(1, prev_z.get_height() // block)
        small_prev = pygame.transform.scale(prev_z, (pw, ph))
        big_prev = pygame.transform.scale(small_prev, prev_z.get_size())
        cw = max(1, curr_z.get_width() // block)
        ch = max(1, curr_z.get_height() // block)
        small_curr = pygame.transform.scale(curr_z, (cw, ch))
        big_curr = pygame.transform.scale(small_curr, curr_z.get_size())
        screen.blit(big_prev, (-ox, -oy))
        big_curr.set_alpha(int(t * 255))
        screen.blit(big_curr, (-ox, -oy))


def pil_to_surface(img: Image.Image, size: tuple) -> pygame.Surface:
    img = img.resize(size, Image.LANCZOS)
    return pygame.image.fromstring(img.tobytes(), img.size, img.mode)


_text_cache = {}
_TEXT_CACHE_MAX = 400


def render_text_with_shadow(font: pygame.font.Font, text: str, color, shadow=(0, 0, 0)):
    """Rende il testo con ombra. Le surface sono in cache: lo stesso testo viene
    ridisegnato ogni frame a 60 fps. Ritorna una COPIA (il chiamante usa set_alpha)."""
    key = (id(font), text, tuple(color), tuple(shadow))
    cached = _text_cache.get(key)
    if cached is None:
        if len(_text_cache) >= _TEXT_CACHE_MAX:
            _text_cache.clear()
        cached = _render_text_with_shadow(font, text, color, shadow)
        _text_cache[key] = cached
    return cached.copy()


def _render_text_with_shadow(font: pygame.font.Font, text: str, color, shadow=(0, 0, 0)):
    main = font.render(text, True, color)
    shadow_surf = font.render(text, True, shadow)
    out = pygame.Surface((main.get_width() + 4, main.get_height() + 4), pygame.SRCALPHA)
    out.blit(shadow_surf, (3, 3))
    out.blit(main, (0, 0))
    return out


def wrap_text(text: str, font: pygame.font.Font, max_width: int) -> list:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if font.size(test)[0] <= max_width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _toggle_fullscreen_safe():
    """Toggla fullscreen senza ricreare il renderer (set_mode dopo SCALED crasha
    su molti driver Windows con 'failed to create renderer')."""
    try:
        pygame.display.toggle_fullscreen()
        return True
    except pygame.error as e:
        print(f"[display] toggle_fullscreen fallito: {e}")
        return False


def display_loop(image_queue: queue.Queue, video_frame_queue: queue.Queue, stop_event: threading.Event):
    pygame.init()
    # Mode iniziale: SCALED + RESIZABLE. toggle_fullscreen() poi switcherà senza ricreare.
    screen = pygame.display.set_mode((DISPLAY_W, DISPLAY_H), pygame.SCALED | pygame.RESIZABLE)
    if START_FULLSCREEN:
        _toggle_fullscreen_safe()
    pygame.display.set_caption("Visual Lyrics — Karaoke")
    clock = pygame.time.Clock()

    try:
        font_big = pygame.font.SysFont("Segoe UI,Arial,DejaVu Sans", FONT_SIZE, bold=True)
        font_med = pygame.font.SysFont("Segoe UI,Arial,DejaVu Sans", FONT_SIZE_SMALL)
        font_small = pygame.font.SysFont("Segoe UI,Arial,DejaVu Sans", 16)
        font_huge = pygame.font.SysFont("Segoe UI,Arial,DejaVu Sans", 48, bold=True)
    except Exception:
        font_big = pygame.font.Font(None, FONT_SIZE)
        font_med = pygame.font.Font(None, FONT_SIZE_SMALL)
        font_small = pygame.font.Font(None, 16)
        font_huge = pygame.font.Font(None, 48)

    prev_surf = pygame.Surface((DISPLAY_W, DISPLAY_H))
    tint_surf = pygame.Surface((DISPLAY_W, DISPLAY_H))   # riusata ogni frame per i tint
    curr_surf = pygame.Surface((DISPLAY_W, DISPLAY_H))
    fade_start = time.time()
    fade_duration = CROSSFADE_TEXT
    current_transition_kind = "fade"
    current_transition_params = {}

    # Buffer di immagini pre-generate (predictive) ordinate per show_at
    pending_images = []  # list of (img_pil, fade_dur, show_at)

    # Allineiamo i flag iniziali del pannello al display
    ui_flags.show_lyric = True
    ui_flags.show_info = False
    show_help = True
    help_until = time.time() + 7.0
    is_fullscreen = START_FULLSCREEN

    smooth_energy = 0.0
    smooth_bass = 0.0
    smooth_treble = 0.0
    last_seen_beat = 0
    beat_time = 0.0

    last_zoom_key = None
    last_zoomed = None
    last_video_frame_time = 0.0

    while not stop_event.is_set():
        # ---- eventi ----
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                stop_event.set()
                break
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    stop_event.set()
                    break
                elif ev.key == pygame.K_f:
                    if _toggle_fullscreen_safe():
                        is_fullscreen = not is_fullscreen
                        last_zoom_key = None
                elif ev.key == pygame.K_l:
                    ui_flags.show_lyric = not ui_flags.show_lyric
                elif ev.key == pygame.K_i:
                    ui_flags.show_info = not ui_flags.show_info
                elif ev.key == pygame.K_h:
                    show_help = not show_help
                    help_until = time.time() + 6.0 if show_help else 0.0
                elif ev.key == pygame.K_s:
                    if ev.mod & pygame.KMOD_SHIFT:
                        prev_style()
                    else:
                        next_style()
                    print(f"[stile] {current_preset()['name']}")
                elif ev.key == pygame.K_SPACE:
                    sync_state.resync_to_current_line()
                    print("[sync] re-sync alla riga corrente")
                elif ev.key == pygame.K_LEFT:
                    sync_state.adjust_offset(-MANUAL_OFFSET_STEP)
                elif ev.key == pygame.K_RIGHT:
                    sync_state.adjust_offset(+MANUAL_OFFSET_STEP)
                elif ev.key == pygame.K_UP:
                    sync_state.jump_line(-1)
                elif ev.key == pygame.K_DOWN:
                    sync_state.jump_line(+1)

        # ---- richiesta fullscreen dal pannello controlli ----
        if ui_flags.fullscreen_request:
            ui_flags.fullscreen_request = False
            if _toggle_fullscreen_safe():
                is_fullscreen = not is_fullscreen
                last_zoom_key = None

        # ---- raccogli tutte le nuove immagini in arrivo nel buffer ----
        try:
            while True:
                item = image_queue.get_nowait()
                # item può essere (img, fade) (vecchio formato) o (img, fade, show_at)
                if len(item) == 2:
                    img_pil, fade_dur = item
                    show_at = 0.0  # mostra subito
                else:
                    img_pil, fade_dur, show_at = item
                pending_images.append((img_pil, fade_dur, show_at))
        except queue.Empty:
            pass

        # mantieni ordine cronologico (importante per predictive)
        pending_images.sort(key=lambda x: x[2])

        # ---- promuovi la prima immagine "matura" (show_at <= ora) ----
        now_t = time.time()
        while pending_images and pending_images[0][2] <= now_t:
            img_pil, fade_dur, _ = pending_images.pop(0)
            prev_surf = curr_surf
            curr_surf = pil_to_surface(img_pil, (DISPLAY_W, DISPLAY_H))
            fade_start = now_t
            fade_duration = fade_dur
            last_zoom_key = None
            current_transition_kind, current_transition_params = _pick_transition()

        # ---- smoothing valori musicali (alpha = live.energy_smoothing) ----
        a = live.energy_smoothing
        smooth_energy = a * smooth_energy + (1 - a) * music_state.energy
        smooth_bass = a * smooth_bass + (1 - a) * music_state.bass
        smooth_treble = a * smooth_treble + (1 - a) * music_state.treble

        if music_state.beat_count > last_seen_beat:
            last_seen_beat = music_state.beat_count
            beat_time = time.time()

        # ---- crossfade + zoom + pan ----
        t_fade = min(1.0, (time.time() - fade_start) / fade_duration)
        alpha = int(t_fade * 255)

        t_since_beat = time.time() - beat_time
        beat_pulse = math.exp(-live.beat_zoom_decay * t_since_beat)
        zoom = 1.0 + live.beat_zoom_amount * beat_pulse

        now = time.time()
        pan_x = int(math.sin(now * 0.3) * live.energy_pan_amount * smooth_energy)
        pan_y = int(math.cos(now * 0.25) * live.energy_pan_amount * smooth_energy)

        scaled_w = int(DISPLAY_W * zoom)
        scaled_h = int(DISPLAY_H * zoom)
        ox = (scaled_w - DISPLAY_W) // 2 + pan_x
        oy = (scaled_h - DISPLAY_H) // 2 + pan_y

        zoom_key = (round(zoom, 3), pan_x, pan_y, id(curr_surf))
        if zoom_key != last_zoom_key:
            scaled_curr = pygame.transform.smoothscale(curr_surf, (scaled_w, scaled_h))
            scaled_prev = pygame.transform.smoothscale(prev_surf, (scaled_w, scaled_h))
            last_zoom_key = zoom_key
            last_zoomed = (scaled_curr, scaled_prev)
        else:
            scaled_curr, scaled_prev = last_zoomed

        screen.fill((0, 0, 0))
        # transizione scelta quando è arrivata l'immagine corrente
        t_norm = min(1.0, (time.time() - fade_start) / fade_duration)
        _draw_transition(screen, scaled_prev, scaled_curr, t_norm,
                         ox, oy, current_transition_kind, current_transition_params)

        # ---- tint colore ----
        warm = int(live.bass_tint_strength * smooth_bass)
        cool = int(live.treble_tint_strength * smooth_treble)
        if warm > 0:
            tint_surf.fill((warm, warm // 4, 0))
            screen.blit(tint_surf, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        if cool > 0:
            tint_surf.fill((0, cool // 3, cool))
            screen.blit(tint_surf, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

        # ---- testi karaoke ----
        if ui_flags.show_lyric:
            window = sync_state.get_line_window(LYRIC_LINES_BEFORE, LYRIC_LINES_AFTER)
            wbw = live.word_by_word
            current_word_idx = sync_state.current_word_index() if wbw else -1

            if window:
                # render delle righe
                # Ogni elemento di line_surfs è ( [list_of_(surf, alpha)], is_current )
                # — una sola surface per non-current, una surface per parola per current+wbw
                line_surfs = []
                for text, is_current, is_past in window:
                    if is_current and wbw and current_word_idx >= 0:
                        # render parola-per-parola, andando a capo se la riga è troppo lunga
                        words = text.split()
                        max_w = DISPLAY_W - 120
                        space_w = font_big.size(" ")[0]
                        row, row_w = [], 0
                        for wi, w in enumerate(words):
                            if wi < current_word_idx:
                                # già cantata: bianco/grigio chiaro
                                surf = render_text_with_shadow(font_big, w, (255, 255, 255))
                                surf.set_alpha(180)
                            elif wi == current_word_idx:
                                # corrente: giallo brillante
                                surf = render_text_with_shadow(font_big, w, LYRIC_HIGHLIGHT_COLOR)
                                surf.set_alpha(255)
                            else:
                                # ancora da cantare: bianco semitrasparente
                                surf = render_text_with_shadow(font_big, w, LYRIC_FUTURE_COLOR)
                                surf.set_alpha(140)
                            extra = surf.get_width() + (space_w if row else 0)
                            if row and row_w + extra > max_w:
                                line_surfs.append(("words", row))
                                row, row_w = [], 0
                                extra = surf.get_width()
                            row.append(surf)
                            row_w += extra
                        if row:
                            line_surfs.append(("words", row))
                    else:
                        # rendering classico riga intera
                        if is_current:
                            font_used = font_big
                            color = LYRIC_HIGHLIGHT_COLOR
                            alpha = 255
                        elif is_past:
                            font_used = font_med
                            color = LYRIC_PAST_COLOR
                            alpha = 90
                        else:
                            font_used = font_med
                            color = LYRIC_FUTURE_COLOR
                            alpha = 140
                        wrapped = wrap_text(text, font_used, DISPLAY_W - 120)
                        for wline in wrapped:
                            s = render_text_with_shadow(font_used, wline, color)
                            s.set_alpha(alpha)
                            line_surfs.append(("line", s))

                # calcolo altezza totale per il box di sfondo
                def _height_of(item):
                    kind, payload = item
                    if kind == "line":
                        return payload.get_height()
                    else:  # words: una sola riga di parole, prendiamo il più alto
                        return max((p.get_height() for p in payload), default=0)

                total_h = sum(_height_of(it) for it in line_surfs) + 8 * len(line_surfs)
                box_h = total_h + 30
                box_y = DISPLAY_H - box_h - 20
                box = pygame.Surface((DISPLAY_W, box_h), pygame.SRCALPHA)
                box.fill((0, 0, 0, LYRIC_BOX_ALPHA))
                screen.blit(box, (0, box_y))

                y = box_y + 15
                space_w = font_big.size(" ")[0]
                for kind, payload in line_surfs:
                    if kind == "line":
                        s = payload
                        x = (DISPLAY_W - s.get_width()) // 2
                        screen.blit(s, (x, y))
                        y += s.get_height() + 8
                    else:
                        # words: centra l'intera riga
                        total_w = sum(p.get_width() for p in payload) + space_w * max(0, len(payload) - 1)
                        x = (DISPLAY_W - total_w) // 2
                        h = max((p.get_height() for p in payload), default=0)
                        for p in payload:
                            screen.blit(p, (x, y))
                            x += p.get_width() + space_w
                        y += h + 8

            # info sopra: artist – title + status
            top_lines = []
            if sync_state.title:
                top_lines.append(f"♪ {sync_state.artist} — {sync_state.title}")
            top_lines.append(sync_state.status_message)
            if sync_state.lyrics_lines and sync_state.lyrics_synced:
                pos = sync_state.current_position_seconds()
                top_lines.append(f"pos {pos:5.1f}s  offset {sync_state.manual_offset:+.1f}s")

            box_top = pygame.Surface((DISPLAY_W, 30 * len(top_lines) + 16), pygame.SRCALPHA)
            box_top.fill((0, 0, 0, 110))
            screen.blit(box_top, (0, 0))
            y = 8
            for line in top_lines:
                s = render_text_with_shadow(font_small, line, (220, 220, 220))
                screen.blit(s, (16, y))
                y += 22

        # ---- pannello info ----
        if ui_flags.show_info:
            info_lines = [
                f"FPS {int(clock.get_fps())}",
                f"energy {smooth_energy:.2f}  bass {smooth_bass:.2f}  treble {smooth_treble:.2f}",
                f"beats {music_state.beat_count}",
                f"style {current_preset()['name']}",
                f"song {sync_state.title or '—'}",
                f"lyrics {len(sync_state.lyrics_lines)} righe ({'synced' if sync_state.lyrics_synced else 'plain' if sync_state.lyrics_lines else 'nessuno'})",
            ]
            for i, line in enumerate(info_lines):
                s = render_text_with_shadow(font_small, line, (180, 255, 180))
                screen.blit(s, (12, DISPLAY_H // 2 + i * 18))

        # ---- toast stile ----
        style_age = time.time() - style_state.last_change_time
        if style_state.last_change_time > 0 and style_age < STYLE_TOAST_SECONDS:
            fade = max(0.0, 1.0 - style_age / STYLE_TOAST_SECONDS)
            label = current_preset()["name"]
            toast = render_text_with_shadow(font_huge, label, (255, 255, 255))
            toast.set_alpha(int(255 * fade))
            x = (DISPLAY_W - toast.get_width()) // 2
            y = DISPLAY_H // 2 - toast.get_height() // 2
            box = pygame.Surface((toast.get_width() + 60, toast.get_height() + 30), pygame.SRCALPHA)
            box.fill((0, 0, 0, int(140 * fade)))
            screen.blit(box, (x - 30, y - 15))
            screen.blit(toast, (x, y))

        # ---- help ----
        if show_help and time.time() < help_until:
            for i, line in enumerate(HELP_TEXT):
                s = render_text_with_shadow(font_small, line, (220, 220, 220))
                screen.blit(s, (DISPLAY_W - s.get_width() - 12, 8 + i * 18))

        pygame.display.flip()
        
        # ---- screen capture per video ----
        if getattr(live, "video_enabled", False):
            now_time = time.time()
            if now_time - last_video_frame_time >= 1.0 / 30.0:
                last_video_frame_time = now_time
                try:
                    # pixel RGB grezzi: video_generation li passa direttamente a ffmpeg
                    raw = pygame.image.tostring(screen, "RGB")
                    video_frame_queue.put_nowait((now_time, raw))
                except queue.Full:
                    pass
                except Exception as e:
                    print(f"[display] errore screen capture: {e}")

        clock.tick(60)

    pygame.quit()
