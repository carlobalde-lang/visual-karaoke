"""Pannello di controllo Tkinter (finestra separata).

Mostra:
  - Info canzone corrente + status riconoscimento
  - Riga di testo corrente
  - Selettore preset di stile + campo prompt personalizzato
  - Pulsanti sync (re-sync, ±0.5s, salta riga)
  - Toggle display (fullscreen, lyric, info)
"""

import threading
import tkinter as tk
import customtkinter as ctk

from config import MANUAL_OFFSET_STEP
from sync_state import sync_state
from style_state import (
    style_state, current_preset, next_style, prev_style,
    set_style_by_name, set_custom_override, clamp_index_after_edit,
)
from preset_store import (
    get_presets, update_preset, add_preset, delete_preset, reset_to_builtin,
)
from live_config import live
from audio_capture import list_audio_devices, music_state
from settings_store import request_save
from video_generation import clamp_video_width


def _save_later():
    """Helper: chiede salvataggio debouncato."""
    request_save()


# Stato controlli condiviso con display.py (per i toggle visivi)
class UIFlags:
    fullscreen_request = False        # True per chiedere al display di togglare fullscreen
    show_lyric = True
    show_info = False

ui_flags = UIFlags()


# ============== PRESET EDITOR ==============

def open_preset_editor(parent_root, refresh_callback):
    """Apre una finestra modale per editare il preset attualmente selezionato."""
    presets = get_presets()
    idx = style_state.index % len(presets)
    preset = presets[idx]

    win = ctk.CTkToplevel(parent_root)
    win.title(f"Modifica preset: {preset['name']}")
    win.geometry("560x720")
    win.transient(parent_root)
    win.grab_set()

    pad = {"padx": 10, "pady": 4}

    ctk.CTkLabel(win, text="Nome:", font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
    name_var = tk.StringVar(value=preset["name"])
    ctk.CTkEntry(win, textvariable=name_var).pack(fill="x", padx=10)

    ctk.CTkLabel(win, text="Suffisso di stile (applicato al testo della canzone):",
              font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
    suffix_txt = ctk.CTkTextbox(win, height=60)
    suffix_txt.pack(fill="x", padx=10)
    suffix_txt.insert("1.0", preset["suffix"])

    ctk.CTkLabel(win, text="Prompt astratti CALM (uno per riga — usati in idle a bassa energia):",
              font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
    calm_txt = ctk.CTkTextbox(win, height=120)
    calm_txt.pack(fill="both", expand=True, padx=10)
    calm_txt.insert("1.0", "\n".join(preset["idle_calm"]))

    ctk.CTkLabel(win, text="Prompt astratti ENERGETIC (uno per riga — usati in idle ad alta energia):",
              font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
    energetic_txt = ctk.CTkTextbox(win, height=120)
    energetic_txt.pack(fill="both", expand=True, padx=10)
    energetic_txt.insert("1.0", "\n".join(preset["idle_energetic"]))

    ctk.CTkLabel(win, text="Negative prompt (opzionale — vuoto = default, cosa NON generare):",
              font=("Segoe UI", 9, "bold")).pack(anchor="w", **pad)
    negative_txt = ctk.CTkTextbox(win, height=50)
    negative_txt.pack(fill="x", padx=10)
    negative_txt.insert("1.0", preset.get("negative", ""))

    def save_and_close():
        new_name = name_var.get().strip() or "(senza nome)"
        new_suffix = suffix_txt.get("1.0", "end").strip()
        new_calm = [l.strip() for l in calm_txt.get("1.0", "end").splitlines() if l.strip()]
        new_energetic = [l.strip() for l in energetic_txt.get("1.0", "end").splitlines() if l.strip()]
        if not new_calm:
            new_calm = ["abstract flowing colors, dreamy"]
        if not new_energetic:
            new_energetic = ["explosive vibrant abstract motion"]
        new_negative = " ".join(negative_txt.get("1.0", "end").split())
        update_preset(idx, new_name, new_suffix, new_calm, new_energetic, new_negative)
        refresh_callback()
        win.destroy()

    btn_row = ctk.CTkFrame(win, fg_color="transparent")
    btn_row.pack(fill="x", padx=10, pady=10)
    ctk.CTkButton(btn_row, text="💾 Salva", command=save_and_close).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(btn_row, text="Annulla", command=win.destroy).pack(side="left", expand=True, fill="x", padx=2)


def create_new_preset(refresh_callback):
    """Crea un nuovo preset clonando quello corrente, lo seleziona, apre l'editor."""
    presets = get_presets()
    cur = presets[style_state.index % len(presets)]
    new = {
        "name": f"{cur['name']} (copia)",
        "suffix": cur["suffix"],
        "idle_calm": list(cur["idle_calm"]),
        "idle_energetic": list(cur["idle_energetic"]),
        "negative": cur.get("negative", ""),
    }
    new_idx = add_preset(new)
    style_state.index = new_idx
    refresh_callback()


def delete_current_preset(refresh_callback):
    """Elimina il preset attivo. Salvaguardia: ne deve restare almeno uno."""
    if delete_preset(style_state.index):
        clamp_index_after_edit()
        refresh_callback()
    else:
        from tkinter import messagebox
        messagebox.showwarning("Impossibile eliminare",
                              "Deve restare almeno un preset.\nUsa 'Ripristina default' per recuperare i built-in.")


def reset_all_presets(refresh_callback):
    """Ripristina i preset built-in (sovrascrive user_presets.json)."""
    from tkinter import messagebox
    if messagebox.askyesno("Ripristinare i preset di default?",
                           "Tutti i tuoi preset personalizzati saranno sostituiti dai built-in.\n\nProcedere?"):
        reset_to_builtin()
        style_state.index = 0
        refresh_callback()


# ============== SLIDER HELPER ==============

# Registro globale degli slider per poterli aggiornare da preset performance
_slider_registry = {}  # attr_name → {"scale", "lbl", "fmt", "as_int", "step"}


def make_slider(parent, label_text, attr, vmin, vmax, *,
                fmt="{:.2f}", as_int=False, step=None, on_change_extra=None):
    """Crea uno slider connesso a live.<attr>. Salva in _slider_registry per
    poterlo aggiornare programmaticamente (preset performance)."""
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(4, 0), padx=10)
    
    ctk.CTkLabel(row, text=label_text, font=("Segoe UI", 9)).pack(side="left")

    initial = getattr(live, attr)
    val_lbl = ctk.CTkLabel(row, text=fmt.format(initial),
                        font=("Consolas", 9), text_color="#aaa", width=50, anchor="e")
    val_lbl.pack(side="right")

    scale = ctk.CTkSlider(parent, from_=vmin, to=vmax, command=None)
    scale.set(initial)
    scale.pack(fill="x", padx=10, pady=(2, 5))

    def on_change(v):
        x = float(v)
        if step:
            x = round(x / step) * step
        if as_int:
            x = int(round(x))
        setattr(live, attr, x)
        val_lbl.configure(text=fmt.format(x))
        # auto-save debouncato
        try:
            from settings_store import request_save
            request_save()
        except Exception:
            pass
        if on_change_extra:
            on_change_extra(x)

    scale.configure(command=on_change)
    _slider_registry[attr] = {"scale": scale, "lbl": val_lbl, "fmt": fmt,
                               "as_int": as_int, "step": step}
    return scale


def set_slider_value(attr: str, new_value):
    """Aggiorna il valore di uno slider già creato (lo scale visivo + la label).
    Usato dai preset performance."""
    s = _slider_registry.get(attr)
    if not s:
        return
    s["scale"].set(new_value)  # triggera on_change → aggiorna live + label


def apply_performance_preset(name: str):
    """Applica un set di valori coordinati. Modifica live e aggiorna gli slider."""
    is_lightning = "lightning" in live.current_model.lower()
    is_lcm = "lcm" in live.current_model.lower()
    
    presets = {
        "fast": {
            "num_steps": 4 if (is_lightning or is_lcm) else 1,
            "img_size_text": 512, "img_size_idle": 256,
            "crossfade_text": 1.0, "crossfade_idle": 0.2,
            "idle_walk_steps": 18,
        },
        "balanced": {
            "num_steps": 6 if (is_lightning or is_lcm) else 2,
            "img_size_text": 512, "img_size_idle": 320,
            "crossfade_text": 1.5, "crossfade_idle": 0.3,
            "idle_walk_steps": 24,
        },
        "quality": {
            "num_steps": 8 if (is_lightning or is_lcm) else 4,
            "img_size_text": 768, "img_size_idle": 384,
            "crossfade_text": 1.8, "crossfade_idle": 0.4,
            "idle_walk_steps": 30,
        },
    }
    preset = presets.get(name)
    if not preset:
        return
    for attr, value in preset.items():
        set_slider_value(attr, value)
    print(f"[performance] preset '{name}' applicato")


def control_panel_thread(stop_event: threading.Event):
    """Avvia la finestra Tkinter dei controlli su questo thread."""
    _run_control_panel(stop_event)
    # Libera gli oggetti Tk QUI, nel thread di Tk. Se restano vivi fino alla
    # chiusura del programma, Python li cancella dal thread principale e Tk
    # stampa "RuntimeError: main thread is not in main loop".
    import gc
    _slider_registry.clear()
    gc.collect()


def _run_control_panel(stop_event: threading.Event):
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    root.title("Visual Lyrics — Controlli")
    root.geometry("460x900")
    root.minsize(420, 600)

    # Rendiamo la finestra scrollabile — abbiamo molti slider
    scroll_frame = ctk.CTkScrollableFrame(root)
    scroll_frame.pack(fill="both", expand=True, padx=10, pady=10)

    # =========== HEADER: canzone + status ===========
    header = ctk.CTkFrame(scroll_frame)
    header.pack(fill="x", padx=10, pady=(10, 6))
    
    ctk.CTkLabel(header, text="📻 In riproduzione", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    lbl_song = ctk.CTkLabel(header, text="—", font=("Segoe UI", 11, "bold"), wraplength=400)
    lbl_song.pack(anchor="w", padx=10)
    lbl_status = ctk.CTkLabel(header, text="in ascolto...", font=("Segoe UI", 9), text_color="#aaa")
    lbl_status.pack(anchor="w", pady=(2, 0), padx=10)
    lbl_lyrics_info = ctk.CTkLabel(header, text="testi: —", font=("Segoe UI", 9), text_color="#aaa")
    lbl_lyrics_info.pack(anchor="w", padx=10)

    lbl_current = ctk.CTkLabel(
        header, text="—", font=("Segoe UI", 12, "italic"),
        text_color="#ffcc00", wraplength=400, justify="left",
    )
    lbl_current.pack(anchor="w", pady=(6, 5), padx=10)

    def force_recognition():
        if sync_state.recognizing:
            return  # già in corso, ignoro
        sync_state.force_recognition_now = True
        sync_state.status_message = "forzato — identifico la canzone"

    btn_force = ctk.CTkButton(header, text="🔄 Forza riconoscimento Shazam",
                              command=force_recognition)
    btn_force.pack(fill="x", pady=(8, 5), padx=10)

    auto_sync_var = tk.BooleanVar(value=sync_state.auto_sync_enabled)

    def on_auto_sync_toggle():
        sync_state.auto_sync_enabled = auto_sync_var.get()
        print(f"[auto-sync] {'attivo' if auto_sync_var.get() else 'disattivato'}")
        _save_later()

    auto_sync_check = ctk.CTkCheckBox(header,
                    text="🎯 Auto-sync da Shazam",
                    variable=auto_sync_var, command=on_auto_sync_toggle)
    auto_sync_check.pack(anchor="w", pady=(4, 5), padx=10)

    # =========== SYNC ===========
    sync_frame = ctk.CTkFrame(scroll_frame)
    sync_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(sync_frame, text="⏱️ Sync karaoke", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    btn_resync = ctk.CTkButton(sync_frame, text="Re-sync alla riga corrente (SPACE)",
                                command=sync_state.resync_to_current_line)
    btn_resync.pack(fill="x", pady=(5, 5), padx=10)

    row1 = ctk.CTkFrame(sync_frame, fg_color="transparent")
    row1.pack(fill="x", padx=10, pady=2)
    ctk.CTkButton(row1, text=f"−{MANUAL_OFFSET_STEP}s",
               command=lambda: sync_state.adjust_offset(-MANUAL_OFFSET_STEP)).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(row1, text=f"+{MANUAL_OFFSET_STEP}s",
               command=lambda: sync_state.adjust_offset(+MANUAL_OFFSET_STEP)).pack(side="left", expand=True, fill="x", padx=2)

    row2 = ctk.CTkFrame(sync_frame, fg_color="transparent")
    row2.pack(fill="x", padx=10, pady=(2, 5))
    ctk.CTkButton(row2, text="↑ riga prec",
               command=lambda: sync_state.jump_line(-1)).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(row2, text="↓ riga succ",
               command=lambda: sync_state.jump_line(+1)).pack(side="left", expand=True, fill="x", padx=2)

    lbl_sync_pos = ctk.CTkLabel(sync_frame, text="posizione: —", font=("Segoe UI", 9), text_color="#aaa")
    lbl_sync_pos.pack(anchor="w", pady=(2, 5), padx=10)

    # =========== STILE ===========
    style_frame = ctk.CTkFrame(scroll_frame)
    style_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(style_frame, text="🎨 Stile visuals", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    ctk.CTkLabel(style_frame, text="Preset:", font=("Segoe UI", 9)).pack(anchor="w", padx=10)

    preset_var = tk.StringVar(value=current_preset()["name"])
    
    def on_preset_change(choice):
        set_style_by_name(choice)
        _save_later()

    cb_preset = ctk.CTkOptionMenu(style_frame, variable=preset_var,
                                  values=[p["name"] for p in get_presets()],
                                  command=on_preset_change)
    cb_preset.pack(fill="x", pady=(2, 6), padx=10)

    def refresh_combobox():
        cb_preset.configure(values=[p["name"] for p in get_presets()])
        preset_var.set(current_preset()["name"])

    row_nav = ctk.CTkFrame(style_frame, fg_color="transparent")
    row_nav.pack(fill="x", padx=10)
    ctk.CTkButton(row_nav, text="← prec",
               command=lambda: (prev_style(), preset_var.set(current_preset()["name"]))
               ).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(row_nav, text="succ →",
               command=lambda: (next_style(), preset_var.set(current_preset()["name"]))
               ).pack(side="left", expand=True, fill="x", padx=2)

    # Pulsanti gestione preset
    row_edit = ctk.CTkFrame(style_frame, fg_color="transparent")
    row_edit.pack(fill="x", padx=10, pady=(6, 0))
    ctk.CTkButton(row_edit, text="✎ Modifica preset...",
               command=lambda: open_preset_editor(root, refresh_combobox)
               ).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(row_edit, text="+ Nuovo",
               command=lambda: create_new_preset(refresh_combobox)
               ).pack(side="left", expand=True, fill="x", padx=2)

    row_edit2 = ctk.CTkFrame(style_frame, fg_color="transparent")
    row_edit2.pack(fill="x", padx=10, pady=(4, 5))
    ctk.CTkButton(row_edit2, text="🗑 Elimina preset",
               command=lambda: delete_current_preset(refresh_combobox)
               ).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(row_edit2, text="↩ Ripristina default",
               command=lambda: reset_all_presets(refresh_combobox)
               ).pack(side="left", expand=True, fill="x", padx=2)

    # Thin frame as separator
    ctk.CTkFrame(style_frame, height=1, fg_color="#444").pack(fill="x", pady=8, padx=10)

    # --- Modalità mix casuale ---
    shuffle_var = tk.BooleanVar(value=style_state.shuffle_mode)

    def on_shuffle_toggle():
        style_state.shuffle_mode = shuffle_var.get()
        print(f"[stile] mix casuale {'attivo' if shuffle_var.get() else 'disattivato'}")
        _save_later()

    shuffle_check = ctk.CTkCheckBox(style_frame,
                    text="🎲 Mix casuale",
                    variable=shuffle_var, command=on_shuffle_toggle)
    shuffle_check.pack(anchor="w", padx=10)
    
    ctk.CTkLabel(style_frame,
              text="quando attivo, ignora il preset selezionato e pesca a caso da tutti.",
              font=("Segoe UI", 8), text_color="#aaa").pack(anchor="w", padx=10)

    ctk.CTkFrame(style_frame, height=1, fg_color="#444").pack(fill="x", pady=8, padx=10)

    ctk.CTkLabel(style_frame, text="Stile personalizzato (override):",
              font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(5, 0))
    ctk.CTkLabel(style_frame,
              text="se non vuoto, sostituisce il suffisso del preset.\nesempi: 'oil painting, classical art' / 'cyberpunk neon, dark moody'",
              font=("Segoe UI", 8), text_color="#aaa", justify="left").pack(anchor="w", padx=10)

    txt_custom = ctk.CTkTextbox(style_frame, height=60)
    txt_custom.pack(fill="x", pady=(4, 4), padx=10)

    row_custom = ctk.CTkFrame(style_frame, fg_color="transparent")
    row_custom.pack(fill="x", padx=10, pady=(0, 5))

    def apply_custom():
        text = txt_custom.get("1.0", "end").strip()
        set_custom_override(text)
        print(f"[stile custom] {'attivo' if text else 'disattivato'}: {text!r}")

    def clear_custom():
        txt_custom.delete("1.0", "end")
        set_custom_override("")
        print("[stile custom] disattivato")

    ctk.CTkButton(row_custom, text="Applica", command=apply_custom).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(row_custom, text="Pulisci", command=clear_custom).pack(side="left", expand=True, fill="x", padx=2)

    # =========== AUDIO INPUT ===========
    audio_frame = ctk.CTkFrame(scroll_frame)
    audio_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(audio_frame, text="🎤 Sorgente audio", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    ctk.CTkLabel(audio_frame, text="Da quale device leggere:", font=("Segoe UI", 9)).pack(anchor="w", padx=10)

    # Lista iniziale device
    devices_state = {"list": list_audio_devices()}
    default_label = "🔄 Default speaker (segue Windows)"

    def build_label_list():
        return [default_label] + [d["label"] for d in devices_state["list"]]

    audio_device_var = tk.StringVar(value=default_label)
    
    def on_audio_device_change(choice):
        if choice == default_label:
            live.audio_device_key = None
            print("[audio] impostato device DEFAULT")
        else:
            for d in devices_state["list"]:
                if d["label"] == choice:
                    live.audio_device_key = d["key"]
                    print(f"[audio] impostato device: {d['label']}")
                    break
        _save_later()

    cb_audio = ctk.CTkOptionMenu(audio_frame, variable=audio_device_var,
                                 values=build_label_list(),
                                 command=on_audio_device_change)
    cb_audio.pack(fill="x", pady=(2, 4), padx=10)

    def refresh_devices():
        devices_state["list"] = list_audio_devices()
        cb_audio.configure(values=build_label_list())
        print(f"[audio] {len(devices_state['list'])} device trovati")

    ctk.CTkButton(audio_frame, text="↻ Aggiorna lista device",
                  command=refresh_devices).pack(fill="x", pady=(4, 5), padx=10)

    lbl_audio_status = ctk.CTkLabel(audio_frame, text="attivo: —",
                                  font=("Segoe UI", 9), text_color="#aaa")
    lbl_audio_status.pack(anchor="w", pady=(2, 5), padx=10)

    # =========== DISPLAY ===========
    display_frame = ctk.CTkFrame(scroll_frame)
    display_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(display_frame, text="📺 Display", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    show_lyric_var = tk.BooleanVar(value=ui_flags.show_lyric)
    show_info_var = tk.BooleanVar(value=ui_flags.show_info)

    def on_lyric_toggle():
        ui_flags.show_lyric = show_lyric_var.get()

    def on_info_toggle():
        ui_flags.show_info = show_info_var.get()

    def request_fullscreen():
        ui_flags.fullscreen_request = True

    ctk.CTkCheckBox(display_frame, text="Mostra testi karaoke (L)",
                    variable=show_lyric_var, command=on_lyric_toggle).pack(anchor="w", padx=10, pady=2)
    ctk.CTkCheckBox(display_frame, text="Mostra info debug (I)",
                    variable=show_info_var, command=on_info_toggle).pack(anchor="w", padx=10, pady=2)
    ctk.CTkButton(display_frame, text="Toggle fullscreen (F)",
               command=request_fullscreen).pack(fill="x", pady=(6, 5), padx=10)

    # =========== TRANSIZIONI ===========
    transitions_frame = ctk.CTkFrame(scroll_frame)
    transitions_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(transitions_frame, text="🔄 Transizioni tra immagini", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    ctk.CTkLabel(transitions_frame,
              text="Spunta una o più transizioni. Se ne attivi più di una, ad ogni nuova immagine viene scelta a caso fra quelle attive.",
              font=("Segoe UI", 8), text_color="#aaa", wraplength=380, justify="left").pack(anchor="w", pady=(0, 6), padx=10)

    transition_labels = {
        "fade":     "Fade — crossfade classico (dissolvenza)",
        "slide":    "Slide — nuova entra da un lato (random)",
        "zoom":     "Zoom — nuova zoom-in dal centro",
        "wipe":     "Wipe — tendina lineare (random)",
        "glitch":   "Glitch — rivelazione a blocchi pseudo-random",
        "pixelate": "Pixelate — pixelazione e ritorno nitido",
    }

    transition_vars = {}
    for key, label in transition_labels.items():
        var = tk.BooleanVar(value=live.transitions_enabled.get(key, False))
        transition_vars[key] = var

        def make_toggler(k=key, v=var):
            def toggle():
                live.transitions_enabled[k] = v.get()
                active = [name for name, val in live.transitions_enabled.items() if val]
                print(f"[transizioni] attive: {active or ['fade (fallback)']}")
                _save_later()
            return toggle

        ctk.CTkCheckBox(transitions_frame, text=label,
                        variable=var, command=make_toggler()).pack(anchor="w", padx=10, pady=2)

    # =========== FUNZIONALITÀ V2 ===========
    v2_frame = ctk.CTkFrame(scroll_frame)
    v2_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(v2_frame, text="🚀 Funzionalità V2", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    wbw_var = tk.BooleanVar(value=live.word_by_word)
    def on_wbw_toggle():
        live.word_by_word = wbw_var.get()
        _save_later()
    ctk.CTkCheckBox(v2_frame, text="Evidenzia parola per parola (Word-by-word)",
                    variable=wbw_var, command=on_wbw_toggle).pack(anchor="w", padx=10, pady=2)

    img_cont_var = tk.BooleanVar(value=live.use_image_continuity)
    def on_img_cont_toggle():
        live.use_image_continuity = img_cont_var.get()
        _save_later()
    ctk.CTkCheckBox(v2_frame, text="Continuità visiva (img2img)",
                    variable=img_cont_var, command=on_img_cont_toggle).pack(anchor="w", padx=10, pady=(4, 2))

    make_slider(v2_frame, "↳ Forza continuità (basso = più simile)",
                "image_continuity_strength", 0.1, 0.95, fmt="{:.2f}")

    ctk.CTkFrame(v2_frame, height=1, fg_color="#444").pack(fill="x", pady=8, padx=10)

    make_slider(v2_frame, "Anticipo generazione predittiva (s)",
                "predictive_lookahead", 0.0, 3.0, fmt="{:.1f}s")
    make_slider(v2_frame, "Pausa max riga successiva prima di idle (s)",
                "long_break_threshold", 5.0, 30.0, fmt="{:.1f}s")

    # =========== MODELLO GENERAZIONE ===========
    model_frame = ctk.CTkFrame(scroll_frame)
    model_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(model_frame, text="🧠 Modello Generazione", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    ctk.CTkLabel(model_frame, text="Seleziona modello (VRAM consigliata):", font=("Segoe UI", 9)).pack(anchor="w", padx=10)

    models_info = {
        # --- IMMAGINI (Solo Testo -> Immagine Singola) ---
        "stabilityai/sd-turbo": "[IMG] SD Turbo (~3 GB VRAM)",
        "stabilityai/sdxl-turbo": "[IMG] SDXL Turbo (~6.5 GB VRAM)",
        "Tongyi-MAI/Z-Image-Turbo": "[QUALITÀ] Z-Image Turbo 4-bit (lento, ~7 GB VRAM, ~13 GB download)",
        "cagliostrolab/animagine-xl-3.1": "[IMG] Animagine XL 3.1 (Anime, ~6.5 GB VRAM)",
        
        # --- FAST (pochi step, ideali per l'animazione continua) ---
        # Usiamo modelli veloci (SD1.5 LCM o SDXS) per stare in 4GB VRAM!
        "SimianLuo/LCM_Dreamshaper_v7": "[FAST] LCM DreamShaper v7 (~3 GB VRAM)",
        "IDKiro/sdxs-512-dreamshaper": "[FAST] SDXS 512 DreamShaper (~2.5 GB VRAM)",
        
        # Modelli veloci SDXL per 8GB VRAM
        "RunDiffusion/Juggernaut-XL-Lightning": "[FAST] Juggernaut XL Lightning (~6.5 GB VRAM)",
        "Lykon/dreamshaper-xl-v2-turbo": "[FAST] DreamShaper XL Turbo (~6.5 GB VRAM)",
    }
    

    # Scansiona cartella modelli custom
    import os
    custom_dir = "models/custom"
    if os.path.exists(custom_dir):
        for f in os.listdir(custom_dir):
            if f.endswith(".safetensors"):
                full_path = os.path.join(custom_dir, f)
                models_info[full_path] = f"Custom: {f} (~6.5 GB VRAM)"

    model_options = list(models_info.values())
    model_keys = list(models_info.keys())

    # Trova l'indice del modello corrente
    current_model_key = live.current_model
    current_model_idx = 0
    if current_model_key in model_keys:
        current_model_idx = model_keys.index(current_model_key)

    model_var = tk.StringVar(value=model_options[current_model_idx])
    
    def on_model_change(choice):
        selected_key = None
        for k, v in models_info.items():
            if v == choice:
                selected_key = k
                break
        
        if selected_key and selected_key != live.current_model:
            live.current_model = selected_key
            
            # Suggerisci guidance in base al modello
            if "z-image" in selected_key.lower():
                set_slider_value("guidance_scale", 0.0)
                set_slider_value("num_steps", 8)
            elif "lightning" in selected_key.lower():
                set_slider_value("guidance_scale", 1.0)
                set_slider_value("num_steps", 4)
            elif "turbo" in selected_key.lower():
                set_slider_value("guidance_scale", 1.5)
                set_slider_value("num_steps", 2)
            elif "sdxs" in selected_key.lower():
                set_slider_value("guidance_scale", 1.0)
                set_slider_value("num_steps", 1)
            elif "lcm" in selected_key.lower():
                set_slider_value("guidance_scale", 1.0)
                set_slider_value("num_steps", 4)
            else:
                set_slider_value("guidance_scale", 7.5)
                
            from settings_store import request_save
            request_save()
            
            import os
            if not os.path.isfile(selected_key):
                from model_manager import start_model_download
                start_model_download(selected_key)
            else:
                print(f"[sd] Modello locale selezionato, salto download: {selected_key}")
                lbl_model_status.configure(text="Stato: Modello locale pronto")
                from sync_state import sync_state
                sync_state.new_model_ready = True


    cb_model = ctk.CTkOptionMenu(model_frame, variable=model_var, values=model_options, command=on_model_change)
    cb_model.pack(fill="x", pady=(2, 6), padx=10)
    make_slider(model_frame, "Peso LoRA (Forza stile/velocità)",
                "lora_weight", 0.1, 2.0, fmt="{:.2f}")

    make_slider(model_frame, "Guidance Scale (CFG)",
                "guidance_scale", 0.0, 10.0, fmt="{:.1f}", step=0.5)

    # Scansiona cartella LoRA di stile
    lora_options = ["Nessuno"]
    lora_paths = ["Nessuno"]
    custom_lora_dir = "models/loras"
    if os.path.exists(custom_lora_dir):
        for f in os.listdir(custom_lora_dir):
            if f.endswith(".safetensors"):
                lora_options.append(f)
                lora_paths.append(os.path.join(custom_lora_dir, f))

    ctk.CTkLabel(model_frame, text="Seleziona LoRA di Stile:", font=("Segoe UI", 9)).pack(anchor="w", padx=10, pady=(6, 0))
    
    current_lora_idx = 0
    if live.current_style_lora in lora_paths:
        current_lora_idx = lora_paths.index(live.current_style_lora)
        
    lora_var = tk.StringVar(value=lora_options[current_lora_idx])
    
    def on_lora_change(choice):
        selected_idx = lora_options.index(choice)
        selected_path = lora_paths[selected_idx]
        
        if selected_path != live.current_style_lora:
            live.current_style_lora = selected_path
            print(f"[sd] LoRA di stile cambiato a: {selected_path}")
            sync_state.new_model_ready = True   # il generatore ricarica la pipeline col nuovo LoRA
            from settings_store import request_save
            request_save()

    cb_lora = ctk.CTkOptionMenu(model_frame, variable=lora_var, values=lora_options, command=on_lora_change)
    cb_lora.pack(fill="x", pady=(2, 6), padx=10)

    make_slider(model_frame, "Peso LoRA Stile",
                "style_lora_weight", 0.0, 2.0, fmt="{:.2f}")

    lbl_model_status = ctk.CTkLabel(model_frame, text="Stato: Pronto", font=("Segoe UI", 9), text_color="#aaa")
    lbl_model_status.pack(anchor="w", padx=10, pady=(2, 5))

    prog_model = ctk.CTkProgressBar(model_frame)
    prog_model.set(0.0)
    prog_model.pack(fill="x", pady=(2, 0), padx=10)

    # =========== REGISTRAZIONE VIDEO ===========
    # Indipendente dal modello: non cambia la risoluzione delle immagini SD,
    # registra la finestra visual (con audio) in videos/, un file per canzone.
    video_frame = ctk.CTkFrame(scroll_frame)
    video_frame.pack(fill="x", padx=10, pady=6)
    ctk.CTkLabel(video_frame, text="🎬 Registrazione video", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))
    ctk.CTkLabel(video_frame,
                 text="Registra la finestra visual + audio in videos/, un .mp4 per canzone. Richiede ffmpeg nel PATH.",
                 font=("Segoe UI", 8), text_color="#aaa", wraplength=380, justify="left").pack(anchor="w", padx=10)

    video_var = tk.BooleanVar(value=live.video_enabled)

    def on_video_toggle():
        live.video_enabled = video_var.get()
        _save_later()

    ctk.CTkSwitch(video_frame, text="Registra video", variable=video_var,
                  command=on_video_toggle).pack(anchor="w", padx=10, pady=(4, 2))

    lyrics_only_var = tk.BooleanVar(value=live.video_only_with_lyrics)

    def on_lyrics_only_toggle():
        live.video_only_with_lyrics = lyrics_only_var.get()
        _save_later()

    ctk.CTkCheckBox(video_frame, text="Solo canzoni con testi (salta gameplay, vlog…)",
                    variable=lyrics_only_var, command=on_lyrics_only_toggle).pack(anchor="w", padx=10, pady=2)

    live.video_resolution = clamp_video_width(live.video_resolution)
    video_res_lbl = ctk.CTkLabel(video_frame, text=f"Larghezza video: {live.video_resolution} px", font=("Segoe UI", 9))
    video_res_lbl.pack(anchor="w", padx=10, pady=(4, 0))
    video_slider = ctk.CTkSlider(video_frame, from_=640, to=1920, number_of_steps=10)
    video_slider.set(live.video_resolution)
    video_slider.pack(fill="x", padx=10, pady=(2, 6))

    def on_video_slider_change(v):
        live.video_resolution = clamp_video_width(round(float(v) / 128) * 128)
        video_res_lbl.configure(text=f"Larghezza video: {live.video_resolution} px")
        _save_later()

    video_slider.configure(command=on_video_slider_change)

    # sincronizza lo switch se la registrazione viene disattivata dal programma (es. ffmpeg mancante)
    def sync_video_switch():
        if video_var.get() != live.video_enabled:
            video_var.set(live.video_enabled)
        root.after(1000, sync_video_switch)

    sync_video_switch()

    # =========== PARAMETRI LIVE ===========
    live_frame = ctk.CTkFrame(scroll_frame)
    live_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(live_frame, text="⚙️ Parametri live", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    # — Performance preset (one-click) —
    ctk.CTkLabel(live_frame, text="Performance preset",
              font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)
              
    perf_row = ctk.CTkFrame(live_frame, fg_color="transparent")
    perf_row.pack(fill="x", pady=(2, 8), padx=10)
    
    ctk.CTkButton(perf_row, text="🚀 Veloce",
               command=lambda: apply_performance_preset("fast")
               ).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(perf_row, text="⚖️ Bilanciato",
               command=lambda: apply_performance_preset("balanced")
               ).pack(side="left", expand=True, fill="x", padx=2)
    ctk.CTkButton(perf_row, text="💎 Qualità",
               command=lambda: apply_performance_preset("quality")
               ).pack(side="left", expand=True, fill="x", padx=2)

    ctk.CTkFrame(live_frame, height=1, fg_color="#444").pack(fill="x", pady=4, padx=10)

    # — Qualità SD —
    ctk.CTkLabel(live_frame, text="Qualità immagini", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)
    ctk.CTkLabel(live_frame,
              text="Più step / più px = qualità migliore ma tempo di generazione più lungo.\nTurbo/SDXS: 1-2 step | LCM/Lightning: 4-8 step.\nSopra i 768 px i modelli base possono produrre artefatti.",
              font=("Segoe UI", 8), text_color="#aaa", justify="left").pack(anchor="w", padx=10)
              
    make_slider(live_frame, "Step denoising (1=veloce, 8+=qualità top)",
                "num_steps", 1, 10, fmt="{:.0f}", as_int=True)
    make_slider(live_frame, "Risoluzione immagini sul testo cantato (px)",
                "img_size_text", 384, 1024, fmt="{:.0f}", as_int=True, step=64)
    make_slider(live_frame, "Risoluzione immagini idle astratto (px)",
                "img_size_idle", 192, 768, fmt="{:.0f}", as_int=True, step=64)

    # — Karaoke timing —
    ctk.CTkFrame(live_frame, height=1, fg_color="#444").pack(fill="x", pady=8, padx=10)
    
    ctk.CTkLabel(live_frame, text="Tempistica karaoke", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)
    
    make_slider(live_frame, "Crossfade testo (s)",
                "crossfade_text", 0.3, 3.0, fmt="{:.2f}s")
    make_slider(live_frame, "Crossfade idle (s)",
                "crossfade_idle", 0.1, 1.5, fmt="{:.2f}s")
    make_slider(live_frame, "Frame per walk idle",
                "idle_walk_steps", 8, 60, fmt="{:.0f}", as_int=True)

    # — Effetti reattivi —
    ctk.CTkFrame(live_frame, height=1, fg_color="#444").pack(fill="x", pady=8, padx=10)
    
    ctk.CTkLabel(live_frame, text="Effetti reattivi alla musica", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10)
    
    make_slider(live_frame, "Beat zoom (intensità)",
                "beat_zoom_amount", 0.0, 0.25, fmt="{:.2f}")
    make_slider(live_frame, "Beat zoom decay",
                "beat_zoom_decay", 1.0, 10.0, fmt="{:.1f}")
    make_slider(live_frame, "Pan da energia (px)",
                "energy_pan_amount", 0, 100, fmt="{:.0f}", as_int=True)
    make_slider(live_frame, "Tint caldo dai bassi",
                "bass_tint_strength", 0, 100, fmt="{:.0f}", as_int=True)
    make_slider(live_frame, "Tint freddo dagli alti",
                "treble_tint_strength", 0, 100, fmt="{:.0f}", as_int=True)
    make_slider(live_frame, "Smoothing valori (alto=stabile)",
                "energy_smoothing", 0.0, 0.98, fmt="{:.2f}")

    # =========== PROMPT CORRENTE ===========
    prompt_frame = ctk.CTkFrame(scroll_frame)
    prompt_frame.pack(fill="x", padx=10, pady=6)
    
    ctk.CTkLabel(prompt_frame, text="📝 Prompt SD attualmente in uso", font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=10, pady=(5, 2))

    lbl_prompt_mode = ctk.CTkLabel(prompt_frame, text="modalità: —",
                                font=("Segoe UI", 9, "bold"), text_color="#aaa")
    lbl_prompt_mode.pack(anchor="w", padx=10)

    lbl_prompt_text = ctk.CTkLabel(prompt_frame, text="(nessuna immagine ancora generata)",
                                font=("Consolas", 9), text_color="#fff",
                                wraplength=400, justify="left")
    lbl_prompt_text.pack(anchor="w", pady=(2, 5), padx=10)

    # =========== Footer ===========
    footer = ctk.CTkLabel(scroll_frame, text="Suggerimento: clicca sulla finestra visuals per usare le scorciatoie da tastiera.",
                       font=("Segoe UI", 8), text_color="#888", wraplength=400, justify="left")
    footer.pack(fill="x", padx=10, pady=(5, 10))

    # =========== REFRESH UI da stato condiviso ===========
    tick = {"n": 0}  # contatore per animazione puntini

    def refresh():
        if stop_event.is_set():
            root.destroy()
            return

        tick["n"] += 1

        # song info
        if sync_state.title:
            lbl_song.configure(text=f"{sync_state.artist}\n{sync_state.title}")
        else:
            lbl_song.configure(text="(nessuna canzone identificata)")

        # status con animazione puntini quando si sta riconoscendo
        status_txt = sync_state.status_message
        if sync_state.recognizing:
            dots = "." * ((tick["n"] // 3) % 4)
            status_txt = f"{status_txt}{dots}"
        lbl_status.configure(text=status_txt)

        # disabilita il pulsante "Forza" durante il riconoscimento
        btn_force.configure(state="disabled" if sync_state.recognizing else "normal")
        if sync_state.lyrics_lines:
            lbl_lyrics_info.configure(
                text=f"testi: {sync_state.lyrics_source} — "
                     f"{len(sync_state.lyrics_lines)} righe "
                     f"({'sincronizzate' if sync_state.lyrics_synced else 'plain'})"
            )
        else:
            lbl_lyrics_info.configure(text="testi: non disponibili")

        # current line
        idx = sync_state.current_line_index()
        if 0 <= idx < len(sync_state.lyrics_lines):
            lbl_current.configure(text=f"► {sync_state.lyrics_lines[idx][1]}")
        else:
            lbl_current.configure(text="—")

        # sync pos
        if sync_state.lyrics_lines and sync_state.lyrics_synced:
            pos = sync_state.current_position_seconds()
            lbl_sync_pos.configure(text=f"posizione: {pos:6.1f}s  •  offset manuale: {sync_state.manual_offset:+.1f}s")
        else:
            lbl_sync_pos.configure(text="posizione: —")

        # tieni preset combobox sincronizzato (se cambia con S/Shift+S da tastiera)
        current_name = current_preset()["name"]
        if preset_var.get() != current_name:
            preset_var.set(current_name)
            _save_later()

        # prompt corrente in uso
        mode = style_state.last_prompt_mode or "—"
        mode_label = {"text": "🎤 testo cantato", "idle": "🌊 idle astratto", "—": "—"}.get(mode, mode)
        used = style_state.last_used_preset_name
        if style_state.shuffle_mode and used:
            mode_label = f"{mode_label}  •  🎲 {used}"
        lbl_prompt_mode.configure(text=f"modalità: {mode_label}")
        prompt_text = style_state.last_prompt or "(nessuna immagine ancora generata)"
        lbl_prompt_text.configure(text=prompt_text)

        # device audio attivo
        lbl_audio_status.configure(text=f"attivo: {music_state.current_device_label}")

        # Aggiornamento stato download modello
        if sync_state.is_downloading:
            lbl_model_status.configure(text=f"Stato: {sync_state.download_status}")
            prog_model.set(sync_state.download_progress)
        else:
            if sync_state.new_model_ready:
                lbl_model_status.configure(text="Stato: Nuovo modello pronto! (In caricamento...)")
                prog_model.set(1.0)
            else:
                lbl_model_status.configure(text="Stato: Pronto")
                prog_model.set(0.0)

        root.after(150, refresh)

    refresh()

    # Quando l'utente chiude la finestra controlli, NON chiudiamo l'app — solo la finestra
    def on_close():
        root.withdraw()

    root.protocol("WM_DELETE_WINDOW", on_close)

    root.mainloop()
