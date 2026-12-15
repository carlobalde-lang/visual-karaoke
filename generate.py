"""Generazione immagini con SD-Turbo.

Modalità:
- IDLE: latent walking reattivo alla musica (come v1)
- TEXT: una immagine per riga di testo; v2 aggiunge:
    * Predictive lookahead: genera la PROSSIMA riga prima del suo timestamp
    * Image continuity: img2img dalla immagine precedente per coerenza visiva
    * Long-line fallback: se la prossima riga è oltre N secondi, va in idle
"""

import queue
import random
import threading
import time

import torch
from diffusers import AutoPipelineForText2Image, AutoPipelineForImage2Image

from config import (
    SD_MODEL, GUIDANCE, NEGATIVE_PROMPT,
    ENERGY_MOOD_LOW, ENERGY_MOOD_HIGH, BASS_MOOD, TREBLE_MOOD,
)
from live_config import live
from audio_capture import music_state
from style_state import current_preset, effective_suffix, pick_active_preset, style_state
from sync_state import sync_state


def slerp(a: torch.Tensor, b: torch.Tensor, t: float) -> torch.Tensor:
    a_flat = a.flatten().float()
    b_flat = b.flatten().float()
    dot = torch.dot(a_flat, b_flat) / (a_flat.norm() * b_flat.norm() + 1e-8)
    dot = dot.clamp(-1.0, 1.0)
    theta = torch.acos(dot)
    if theta.abs() < 1e-4:
        return ((1 - t) * a + t * b).to(a.dtype)
    s = torch.sin(theta)
    return ((torch.sin((1 - t) * theta) / s) * a
            + (torch.sin(t * theta) / s) * b).to(a.dtype)


def build_mood_modifier(energy: float, bass: float, treble: float) -> str:
    parts = []
    if energy > 0.65:
        parts.append(ENERGY_MOOD_HIGH)
    elif energy < 0.25:
        parts.append(ENERGY_MOOD_LOW)
    if bass > 0.7:
        parts.append(BASS_MOOD)
    if treble > 0.6:
        parts.append(TREBLE_MOOD)
    return ", ".join(parts)


def pick_idle_prompt_from(preset: dict, energy: float) -> str:
    pool = preset["idle_energetic"] if energy > 0.5 else preset["idle_calm"]
    return random.choice(pool)


def determine_generation_mode(generated_indices: set):
    """Determina se dobbiamo andare in IDLE, NEW_TEXT, o CONTINUOUS_TEXT.
    Ritorna (mode, line_info) dove line_info è (idx, t_line, text)."""
    if not sync_state.lyrics_lines or not sync_state.lyrics_synced:
        return "IDLE", None
        
    pos = sync_state.current_position_seconds()
    lookahead = live.predictive_lookahead
    long_break = live.long_break_threshold
    lyrics = sync_state.lyrics_lines
    
    # 1. C'è una nuova riga da pre-generare (entro il lookahead)?
    for i, (t, txt) in enumerate(lyrics):
        if i in generated_indices:
            continue
        if t - pos < lookahead:
            return "NEW_TEXT", (i, t, txt)
            
    # 2. Qual è la riga corrente?
    current_idx = -1
    for i, (t, txt) in enumerate(lyrics):
        if t <= pos:
            current_idx = i
        else:
            break
            
    if current_idx >= 0:
        # Siamo su una riga. C'è una pausa troppo lunga prima della prossima?
        if current_idx + 1 < len(lyrics):
            next_t = lyrics[current_idx + 1][0]
            if next_t - pos > long_break:
                return "IDLE", None
        # Altrimenti, animazione continua della riga corrente!
        return "CONTINUOUS_TEXT", (current_idx, lyrics[current_idx][0], lyrics[current_idx][1])
    else:
        # Prima della prima riga
        if lyrics[0][0] - pos > long_break:
            return "IDLE", None
        else:
            # Siamo in attesa della prima riga (entro long_break, ma fuori lookahead)
            # Rimaniamo in IDLE finché non scatta il lookahead
            return "IDLE", None


def image_generation_thread(image_queue: queue.Queue, stop_event: threading.Event):
    try:
        print(f"[sd] tentativo caricamento {live.current_model} con variant='fp16'...")
        t2i_pipe = AutoPipelineForText2Image.from_pretrained(live.current_model, torch_dtype=torch.float16, variant="fp16", safety_checker=None, feature_extractor=None, requires_safety_checker=False).to("cuda")
    except Exception as e:
        print(f"[sd] Variante fp16 non disponibile o errore: {e}")
        print(f"[sd] Caricamento {live.current_model} senza variant...")
        t2i_pipe = AutoPipelineForText2Image.from_pretrained(
            live.current_model, torch_dtype=torch.float16, safety_checker=None, feature_extractor=None, requires_safety_checker=False
        ).to("cuda")
    t2i_pipe.set_progress_bar_config(disable=True)
    
    # Ottimizzazioni per Windows
    try:
        t2i_pipe.unet.to(memory_format=torch.channels_last)
        print("[sd] UNet ottimizzato con channels_last")
    except Exception as e:
        print(f"[sd] Errore channels_last: {e}")
        
    try:
        t2i_pipe.enable_attention_slicing()
    except Exception:
        pass

    print("[sd] skip torch.compile (non supportato su Windows senza Triton)")

    # img2img pipeline condivide componenti col t2i (zero VRAM extra)
    i2i_pipe = AutoPipelineForImage2Image.from_pipe(t2i_pipe)
    i2i_pipe.set_progress_bar_config(disable=True)

    print("[sd] pronto (t2i + i2i)")

    current_lora_path = None
    is_fast_model = any(k in live.current_model.lower() for k in ["turbo", "lightning"])
    last_lora_weight = live.lora_weight
    last_style_lora_weight = live.style_lora_weight

    # stato per modalità idle (latent walking)
    walk_prompt = None
    walk_latent_a = None
    walk_latent_b = None
    walk_step = float(live.idle_walk_steps)
    last_seen_beat = 0
    last_img_size_idle = live.img_size_idle

    # stato per modalità testo
    generated_song_id = ""           # se cambia canzone, reset di generated_indices
    generated_indices = set()        # indici delle righe già generate per la canzone corrente
    last_text_image = None           # PIL Image per img2img continuity

    def new_latent(size: int) -> torch.Tensor:
        return torch.randn((1, 4, size // 8, size // 8), device="cuda", dtype=torch.float16)

    def _put_image(img, fade, show_at):
        image_queue.put((img, fade, show_at))

    while not stop_event.is_set():
        # Controlla se c'è un nuovo modello pronto
        if sync_state.new_model_ready:
            print(f"[sd] ricaricamento modello su richiesta: {live.current_model}...")
            
            # Ricarica in variabili temporanee
            try:
                import os
                if os.path.isfile(live.current_model) and live.current_model.endswith(".safetensors"):
                    print(f"[sd] Caricamento modello custom da file: {live.current_model}...")
                    from diffusers import StableDiffusionXLPipeline
                    try:
                        new_t2i = StableDiffusionXLPipeline.from_single_file(
                            live.current_model, torch_dtype=torch.float16, safety_checker=None
                        ).to("cuda")
                    except Exception as e:
                        print(f"[sd] Errore from_single_file: {e}. Provo con fallback per componenti mancanti...")
                        from transformers import CLIPTextModel, CLIPTextModelWithProjection
                        
                        # Carica i text encoder dal modello base SDXL
                        text_encoder = CLIPTextModel.from_pretrained(
                            "stabilityai/stable-diffusion-xl-base-1.0", subfolder="text_encoder", torch_dtype=torch.float16
                        ).to("cuda")
                        text_encoder_2 = CLIPTextModelWithProjection.from_pretrained(
                            "stabilityai/stable-diffusion-xl-base-1.0", subfolder="text_encoder_2", torch_dtype=torch.float16
                        ).to("cuda")
                        
                        new_t2i = StableDiffusionXLPipeline.from_single_file(
                            live.current_model, 
                            text_encoder=text_encoder,
                            text_encoder_2=text_encoder_2,
                            torch_dtype=torch.float16,
                        ).to("cuda")
                else:
                    try:
                        print(f"[sd] tentativo caricamento {live.current_model} con variant='fp16'...")
                        new_t2i = AutoPipelineForText2Image.from_pretrained(
                            live.current_model, torch_dtype=torch.float16, variant="fp16", safety_checker=None
                        ).to("cuda")
                    except Exception as e:
                        print(f"[sd] Variante fp16 non disponibile o errore: {e}")
                        print(f"[sd] Caricamento {live.current_model} senza variant...")
                        new_t2i = AutoPipelineForText2Image.from_pretrained(
                            live.current_model, torch_dtype=torch.float16, safety_checker=None
                        ).to("cuda")
                new_t2i.set_progress_bar_config(disable=True)
                try:
                    new_t2i.enable_attention_slicing()
                except Exception:
                    pass
                
                # Gestione LoRA (Velocità e Stile)
                is_fast_model_temp = any(k in live.current_model.lower() for k in ["turbo", "lightning", "lcm", "sdxs"])
                
                adapters_to_load = []
                adapter_weights = []
                
                # 1. LoRA di velocità (Hyper-SD)
                if not is_fast_model_temp and "xl" in live.current_model.lower():
                    print(f"[sd] Modello non nativo Fast e SDXL rilevato. Carico Hyper-SD LoRA...")
                    try:
                        from huggingface_hub import hf_hub_download
                        from diffusers import DDIMScheduler
                        
                        lora_path = hf_hub_download("ByteDance/Hyper-SD", "Hyper-SDXL-2steps-lora.safetensors")
                        new_t2i.load_lora_weights(lora_path, adapter_name="speed")
                        adapters_to_load.append("speed")
                        adapter_weights.append(live.lora_weight)
                        
                        new_t2i.scheduler = DDIMScheduler.from_config(new_t2i.scheduler.config, timestep_spacing="trailing")
                        print("[sd] Hyper-SD LoRA caricato con successo (impostato a 2 passi).")
                    except Exception as lora_err:
                        print(f"[sd] Errore nel caricamento del LoRA di velocità: {lora_err}")
                
                # 2. LoRA di stile personalizzato
                if live.current_style_lora != "Nessuno" and os.path.exists(live.current_style_lora):
                    print(f"[sd] Carico LoRA di stile custom: {live.current_style_lora}...")
                    try:
                        new_t2i.load_lora_weights(live.current_style_lora, adapter_name="style")
                        adapters_to_load.append("style")
                        adapter_weights.append(live.style_lora_weight)
                        print("[sd] LoRA di stile caricato con successo.")
                    except Exception as style_err:
                        print(f"[sd] Errore nel caricamento del LoRA di stile: {style_err}")
                
                # Attiva gli adapter se presenti
                if adapters_to_load:
                    new_t2i.set_adapters(adapters_to_load, adapter_weights=adapter_weights)
                
                new_i2i = AutoPipelineForImage2Image.from_pipe(new_t2i)
                new_i2i.set_progress_bar_config(disable=True)
                
                # Sostituisci i vecchi solo se il caricamento ha avuto successo
                t2i_pipe = new_t2i
                i2i_pipe = new_i2i
                is_fast_model = is_fast_model_temp
                
                # Rilascia memoria del vecchio
                torch.cuda.empty_cache()
                
                print(f"[sd] modello {live.current_model} caricato con successo.")
            except Exception as e:
                print(f"[sd] Errore nel caricamento del nuovo modello: {e}")
                print("[sd] Mantengo il modello precedente in uso.")
            
            sync_state.new_model_ready = False  # Reset flag
            
        eff_guidance = live.guidance_scale
        
        # Controlla se i pesi dei LoRA sono cambiati
        if live.lora_weight != last_lora_weight or live.style_lora_weight != last_style_lora_weight:
            print(f"[sd] Aggiorno pesi LoRA...")
            try:
                active_adapters = t2i_pipe.get_active_adapters()
                if active_adapters:
                    weights = []
                    for adapter in active_adapters:
                        if adapter == "speed":
                            weights.append(live.lora_weight)
                        elif adapter == "style":
                            weights.append(live.style_lora_weight)
                    
                    t2i_pipe.set_adapters(active_adapters, adapter_weights=weights)
                
                last_lora_weight = live.lora_weight
                last_style_lora_weight = live.style_lora_weight
            except Exception as e:
                print(f"[sd] Errore nell'aggiornamento dei pesi LoRA: {e}")
        
        # snapshot live values
        num_steps = live.num_steps
        img_size_text = live.img_size_text
        img_size_idle = live.img_size_idle
        if getattr(live, "video_enabled", False):
            res = getattr(live, "video_resolution", 256)
            if res <= 0: res = 256
            img_size_text = res
            img_size_idle = res
            
        idle_walk_steps = live.idle_walk_steps
        long_break_threshold = live.long_break_threshold

        # reset del set se la canzone è cambiata
        if sync_state.song_id != generated_song_id:
            generated_song_id = sync_state.song_id
            generated_indices = set()
            last_text_image = None

        if img_size_idle != last_img_size_idle:
            walk_latent_a = walk_latent_b = None
            walk_step = float(idle_walk_steps)
            last_img_size_idle = img_size_idle

        energy = music_state.energy
        bass = music_state.bass
        treble = music_state.treble
        current_beat = music_state.beat_count

        # ---- decide la modalità ----
        mode, line_info = determine_generation_mode(generated_indices)

        # ---- Gestione LoRA dinamico ----
        active_preset = current_preset()
        target_lora = active_preset.get("lora_path", None)
        if target_lora != current_lora_path:
            try:
                if current_lora_path:
                    print(f"[sd] scaricamento LoRA: {current_lora_path}")
                    t2i_pipe.unfuse_lora()
                    t2i_pipe.unload_lora_weights()
                if target_lora:
                    print(f"[sd] caricamento LoRA: {target_lora}")
                    t2i_pipe.load_lora_weights(target_lora)
                    t2i_pipe.fuse_lora()
                current_lora_path = target_lora
            except Exception as e:
                print(f"[sd] errore cambio LoRA: {e}")
                current_lora_path = target_lora  # evita di riprovare all'infinito se rotto

        # ============== IDLE MODE ==============
        if mode == "IDLE":
            beat_hit = current_beat > last_seen_beat
            if beat_hit:
                last_seen_beat = current_beat

            if walk_step >= idle_walk_steps or beat_hit:
                if beat_hit and walk_latent_a is not None and walk_latent_b is not None:
                    t_now = min(1.0, walk_step / max(1, idle_walk_steps - 1))
                    walk_latent_a = slerp(walk_latent_a, walk_latent_b, t_now)
                else:
                    walk_latent_a = walk_latent_b if walk_latent_b is not None else new_latent(img_size_idle)
                walk_latent_b = new_latent(img_size_idle)
                walk_step = 0.0
                if walk_prompt is None or beat_hit and random.random() < 0.4:
                    active_preset = pick_active_preset()
                    walk_prompt = pick_idle_prompt_from(active_preset, energy)

            t = walk_step / max(1, idle_walk_steps - 1)
            latents = slerp(walk_latent_a, walk_latent_b, t)
            walk_step += 0.7 + 3.5 * energy

            style_suffix = effective_suffix()
            full_idle_prompt = f"{walk_prompt}, {style_suffix}" if style_suffix else walk_prompt

            style_state.last_prompt = full_idle_prompt
            style_state.last_prompt_mode = "idle"

            try:
                result = t2i_pipe(
                    prompt=full_idle_prompt, negative_prompt=NEGATIVE_PROMPT, num_inference_steps=num_steps, guidance_scale=eff_guidance,
                    height=img_size_idle, width=img_size_idle, latents=latents,
                )
                new_img = result.images[0]
                _put_image(new_img, 0.3, 0.0)
            except Exception as e:
                print(f"[sd] errore generazione IDLE: {type(e).__name__}: {e}")

            continue

        # ============== TEXT MODE (NEW_TEXT o CONTINUOUS_TEXT) ==============
        idx, t_line, line_text = line_info
        walk_step = float(idle_walk_steps)

        mood = build_mood_modifier(energy, bass, treble)
        pick_active_preset()
        style_suffix = effective_suffix()

        lyric_for_prompt = line_text


        full = f"{lyric_for_prompt}, {style_suffix}"
        if mood:
            full = f"{full}, {mood}"

        style_state.last_prompt = full
        style_state.last_prompt_mode = "text"

        gen = torch.Generator(device="cuda").manual_seed(random.randint(0, 2**31 - 1))

        try:
            if mode == "NEW_TEXT":
                use_continuity = live.use_image_continuity and last_text_image is not None
                if use_continuity:
                    init = last_text_image.resize((img_size_text, img_size_text))
                    strength = max(0.1, min(0.95, live.image_continuity_strength))
                    eff_steps = max(num_steps, int(1.0 / max(strength, 0.05)) + 1)
                    result = i2i_pipe(
                        prompt=full, negative_prompt=NEGATIVE_PROMPT, image=init, strength=strength,
                        num_inference_steps=eff_steps, guidance_scale=eff_guidance, generator=gen,
                    )
                else:
                    result = t2i_pipe(
                        prompt=full, negative_prompt=NEGATIVE_PROMPT, num_inference_steps=num_steps, guidance_scale=eff_guidance,
                        height=img_size_text, width=img_size_text, generator=gen,
                    )
                    
                new_img = result.images[0]
                last_text_image = new_img
                
                # Predictive: lo programma per apparire all'esatto istante della riga
                show_at = sync_state.song_start_time + t_line - sync_state.manual_offset
                show_at = max(show_at, time.time())
                generated_indices.add(idx)
                _put_image(new_img, live.crossfade_text, show_at)

            elif mode == "CONTINUOUS_TEXT":
                # Animazione continua (Breathing / Morphing) guidata dall'audio
                if last_text_image is not None:
                    init = last_text_image.resize((img_size_text, img_size_text))
                    # Strength bassa modulata dall'energia (0.15 tranquillo -> 0.35 forte)
                    # Aumentata la forza per permettere più variazione (era 0.15 + 0.20 * energy)
                    strength = max(0.2, min(0.6, 0.3 + 0.3 * energy))
                    eff_steps = max(num_steps, int(1.0 / max(strength, 0.05)) + 1)
                    result = i2i_pipe(
                        prompt=full, negative_prompt=NEGATIVE_PROMPT, image=init, strength=strength,
                        num_inference_steps=eff_steps, guidance_scale=eff_guidance, generator=gen,
                    )
                    new_img = result.images[0]
                    last_text_image = new_img
                    # Crossfade veloce per simulare un video a ~3-5 fps
                    _put_image(new_img, 0.15, 0.0)
                else:
                    # Fallback (non dovrebbe succedere)
                    result = t2i_pipe(
                        prompt=full, negative_prompt=NEGATIVE_PROMPT, num_inference_steps=num_steps, guidance_scale=eff_guidance,
                        height=img_size_text, width=img_size_text, generator=gen,
                    )
                    last_text_image = result.images[0]
                    _put_image(last_text_image, live.crossfade_text, 0.0)

        except Exception as e:
            print(f"[sd] errore generazione {mode}: {type(e).__name__}: {e}")
            if mode == "NEW_TEXT":
                generated_indices.add(idx)
            continue
