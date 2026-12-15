"""Generazione immagini con SD-Turbo.

Modalità:
- IDLE: latent walking reattivo alla musica (come v1)
- TEXT: una immagine per riga di testo; v2 aggiunge:
    * Predictive lookahead: genera la PROSSIMA riga prima del suo timestamp
    * Image continuity: img2img dalla immagine precedente per coerenza visiva
    * Long-line fallback: se la prossima riga è oltre N secondi, va in idle
"""

import gc
import os
import queue
import random
import threading
import time

import torch
from diffusers import AutoPipelineForText2Image, AutoPipelineForImage2Image

from config import (
    SD_MODEL, NEGATIVE_PROMPT, DISPLAY_W, DISPLAY_H,
    ENERGY_MOOD_LOW, ENERGY_MOOD_HIGH, BASS_MOOD, TREBLE_MOOD,
)
from live_config import live
from audio_capture import music_state
from style_state import effective_negative, effective_suffix, pick_active_preset, style_state
from sync_state import sync_state
from image_dims import generation_dims, is_native_512, with_anatomy_negative
from generation_mode import determine_generation_mode
from zimage import is_zimage, load_zimage_pipeline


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


FAST_MODEL_KEYS = ("turbo", "lightning", "lcm", "sdxs")


def _is_fast_model(model_id: str) -> bool:
    return any(k in model_id.lower() for k in FAST_MODEL_KEYS)


def _is_slow_model(model_id: str) -> bool:
    """Modelli di qualità ma lenti (secondi per immagine): niente animazione
    continua img2img sulla riga corrente, solo un'immagine per riga."""
    return is_zimage(model_id)


def _load_base_pipeline(model_id: str):
    """Carica la pipeline text2image per un modello HF o un file .safetensors (SDXL)."""
    if is_zimage(model_id):
        return load_zimage_pipeline()
    if os.path.isfile(model_id) and model_id.endswith(".safetensors"):
        print(f"[sd] caricamento modello custom da file: {model_id}...")
        from diffusers import StableDiffusionXLPipeline
        try:
            return StableDiffusionXLPipeline.from_single_file(
                model_id, torch_dtype=torch.float16, safety_checker=None
            ).to("cuda")
        except Exception as e:
            print(f"[sd] errore from_single_file: {e}. Provo con i text encoder di SDXL base...")
            from transformers import CLIPTextModel, CLIPTextModelWithProjection
            text_encoder = CLIPTextModel.from_pretrained(
                "stabilityai/stable-diffusion-xl-base-1.0", subfolder="text_encoder", torch_dtype=torch.float16
            )
            text_encoder_2 = CLIPTextModelWithProjection.from_pretrained(
                "stabilityai/stable-diffusion-xl-base-1.0", subfolder="text_encoder_2", torch_dtype=torch.float16
            )
            return StableDiffusionXLPipeline.from_single_file(
                model_id, text_encoder=text_encoder, text_encoder_2=text_encoder_2,
                torch_dtype=torch.float16,
            ).to("cuda")

    try:
        print(f"[sd] caricamento {model_id} (variant fp16)...")
        return AutoPipelineForText2Image.from_pretrained(
            model_id, torch_dtype=torch.float16, variant="fp16", safety_checker=None
        ).to("cuda")
    except Exception as e:
        print(f"[sd] variante fp16 non disponibile ({e}), carico senza variant...")
        return AutoPipelineForText2Image.from_pretrained(
            model_id, torch_dtype=torch.float16, safety_checker=None
        ).to("cuda")


def build_pipelines(model_id: str):
    """Ritorna (t2i, i2i) pronte all'uso, con LoRA di velocità/stile se servono."""
    t2i = _load_base_pipeline(model_id)
    t2i.set_progress_bar_config(disable=True)
    if hasattr(t2i, "unet"):
        try:
            t2i.unet.to(memory_format=torch.channels_last)
        except Exception as e:
            print(f"[sd] channels_last non applicabile: {e}")
        try:
            t2i.enable_attention_slicing()
        except Exception:
            pass

    adapters, weights = [], []

    # 1. LoRA di velocità (Hyper-SD) per modelli SDXL non nativamente veloci
    if not _is_fast_model(model_id) and "xl" in model_id.lower():
        print("[sd] modello SDXL non veloce: carico Hyper-SD LoRA (2 step)...")
        try:
            from huggingface_hub import hf_hub_download
            from diffusers import DDIMScheduler
            lora_path = hf_hub_download("ByteDance/Hyper-SD", "Hyper-SDXL-2steps-lora.safetensors")
            t2i.load_lora_weights(lora_path, adapter_name="speed")
            adapters.append("speed")
            weights.append(live.lora_weight)
            t2i.scheduler = DDIMScheduler.from_config(t2i.scheduler.config, timestep_spacing="trailing")
        except Exception as e:
            print(f"[sd] errore LoRA di velocità: {e}")

    # 2. LoRA di stile scelto dal pannello
    style_lora = live.current_style_lora
    if style_lora and style_lora != "Nessuno" and os.path.exists(style_lora):
        print(f"[sd] carico LoRA di stile: {style_lora}...")
        try:
            t2i.load_lora_weights(style_lora, adapter_name="style")
            adapters.append("style")
            weights.append(live.style_lora_weight)
        except Exception as e:
            print(f"[sd] errore LoRA di stile: {e}")

    if adapters:
        t2i.set_adapters(adapters, adapter_weights=weights)

    # img2img condivide i componenti col t2i (zero VRAM extra)
    i2i = AutoPipelineForImage2Image.from_pipe(t2i)
    i2i.set_progress_bar_config(disable=True)
    return t2i, i2i


def _free_vram():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def image_generation_thread(image_queue: queue.Queue, stop_event: threading.Event):
    t2i_pipe = i2i_pipe = None
    loaded_model = None

    def load_model(model_id: str) -> bool:
        """Libera la VRAM del modello attuale PRIMA di caricare il nuovo (evita OOM
        sulle GPU da 8 GB). Se il nuovo fallisce, ricarica quello precedente."""
        nonlocal t2i_pipe, i2i_pipe, loaded_model
        previous = loaded_model
        t2i_pipe = i2i_pipe = None
        _free_vram()
        candidates = [model_id] + [m for m in (previous, SD_MODEL) if m and m != model_id]
        for candidate in candidates:
            try:
                t2i_pipe, i2i_pipe = build_pipelines(candidate)
                loaded_model = candidate
                live.current_model = candidate
                print(f"[sd] pronto: {candidate}")
                return candidate == model_id
            except Exception as e:
                print(f"[sd] errore caricamento {candidate}: {type(e).__name__}: {e}")
                t2i_pipe = i2i_pipe = None
                _free_vram()
        raise RuntimeError("nessun modello Stable Diffusion caricabile")

    load_model(live.current_model)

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
    last_text_image = None           # PIL Image per img2img continuity (ancora della riga)
    line_seed = 0                    # seed della riga corrente: il morphing resta coerente
    morph_frame = 0                  # contatore fotogrammi del morphing sulla riga

    def new_latent(width: int, height: int) -> torch.Tensor:
        """Rumore iniziale per il latent walk, nella forma giusta per il modello
        caricato (SD/SDXL: 4 canali fp16; Z-Image: 16 canali fp32)."""
        if hasattr(t2i_pipe, "unet"):
            channels, dtype = t2i_pipe.unet.config.in_channels, torch.float16
        else:
            channels, dtype = t2i_pipe.transformer.in_channels, torch.float32
        scale = getattr(t2i_pipe, "vae_scale_factor", 8)
        lat_w = 2 * (width // (scale * 2))
        lat_h = 2 * (height // (scale * 2))
        return torch.randn((1, channels, lat_h, lat_w), device="cuda", dtype=dtype)

    def _put_image(img, fade, show_at):
        image_queue.put((img, fade, show_at))

    while not stop_event.is_set():
        # Nuovo modello / LoRA di stile richiesto dal pannello?
        if sync_state.new_model_ready:
            sync_state.new_model_ready = False
            print(f"[sd] ricaricamento modello su richiesta: {live.current_model}...")
            if not load_model(live.current_model):
                print("[sd] caricamento fallito, rimango sul modello precedente.")
            walk_latent_a = walk_latent_b = None
            walk_step = float(live.idle_walk_steps)
            last_text_image = None
            last_lora_weight = live.lora_weight
            last_style_lora_weight = live.style_lora_weight

        eff_guidance = live.guidance_scale

        # Pesi LoRA cambiati dagli slider?
        if live.lora_weight != last_lora_weight or live.style_lora_weight != last_style_lora_weight:
            try:
                active_adapters = t2i_pipe.get_active_adapters()
                if active_adapters:
                    weights = [live.lora_weight if a == "speed" else live.style_lora_weight
                               for a in active_adapters]
                    t2i_pipe.set_adapters(active_adapters, adapter_weights=weights)
            except Exception as e:
                print(f"[sd] errore aggiornamento pesi LoRA: {e}")
            last_lora_weight = live.lora_weight
            last_style_lora_weight = live.style_lora_weight

        # snapshot live values
        num_steps = live.num_steps
        img_size_text = live.img_size_text
        img_size_idle = live.img_size_idle
        # rapporto del display e risoluzione nativa: niente stiramenti né soggetti duplicati
        text_w, text_h = generation_dims(img_size_text, loaded_model, DISPLAY_W, DISPLAY_H)
        idle_w, idle_h = generation_dims(img_size_idle, loaded_model, DISPLAY_W, DISPLAY_H)
        idle_walk_steps = live.idle_walk_steps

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
        mode, line_info = determine_generation_mode(
            sync_state.lyrics_lines, sync_state.lyrics_synced,
            sync_state.current_position_seconds(), generated_indices,
            live.predictive_lookahead, live.long_break_threshold,
        )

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
                    walk_latent_a = walk_latent_b if walk_latent_b is not None else new_latent(idle_w, idle_h)
                walk_latent_b = new_latent(idle_w, idle_h)
                walk_step = 0.0
                if walk_prompt is None or beat_hit and random.random() < 0.4:
                    active_preset = pick_active_preset()
                    walk_prompt = pick_idle_prompt_from(active_preset, energy)

            t = walk_step / max(1, idle_walk_steps - 1)
            latents = slerp(walk_latent_a, walk_latent_b, t)
            walk_step += 0.7 + 3.5 * energy

            style_suffix = effective_suffix()
            negative = with_anatomy_negative(effective_negative(NEGATIVE_PROMPT))
            full_idle_prompt = f"{walk_prompt}, {style_suffix}" if style_suffix else walk_prompt

            style_state.last_prompt = full_idle_prompt
            style_state.last_prompt_mode = "idle"

            try:
                result = t2i_pipe(
                    prompt=full_idle_prompt, negative_prompt=negative, num_inference_steps=num_steps, guidance_scale=eff_guidance,
                    height=idle_h, width=idle_w, latents=latents,
                )
                new_img = result.images[0]
                _put_image(new_img, live.crossfade_idle, 0.0)
            except Exception as e:
                print(f"[sd] errore generazione IDLE: {type(e).__name__}: {e}")

            continue

        # ============== TEXT MODE (NEW_TEXT o CONTINUOUS_TEXT) ==============
        idx, t_line, line_text = line_info
        walk_step = float(idle_walk_steps)

        mood = build_mood_modifier(energy, bass, treble)
        pick_active_preset()
        style_suffix = effective_suffix()
        negative = with_anatomy_negative(effective_negative(NEGATIVE_PROMPT))

        lyric_for_prompt = line_text


        full = f"{lyric_for_prompt}, {style_suffix}"
        if is_native_512(loaded_model) and "face" in negative.split(", "):
            # i modelli a 512 px sbagliano i primi piani: inquadratura ampia
            full = f"{full}, wide shot"
        if mood:
            full = f"{full}, {mood}"

        style_state.last_prompt = full
        style_state.last_prompt_mode = "text"

        if mode == "NEW_TEXT":
            line_seed = random.randint(0, 2**31 - 1)
            morph_frame = 0
        else:
            morph_frame += 1
        # Morphing: stesso seed per qualche fotogramma, così l'animazione resta coerente
        gen = torch.Generator(device="cuda").manual_seed(line_seed + morph_frame // 4)

        try:
            if mode == "NEW_TEXT":
                use_continuity = live.use_image_continuity and last_text_image is not None
                if use_continuity:
                    init = last_text_image.resize((text_w, text_h))
                    strength = max(0.1, min(0.95, live.image_continuity_strength))
                    eff_steps = max(num_steps, int(1.0 / max(strength, 0.05)) + 1)
                    result = i2i_pipe(
                        prompt=full, negative_prompt=negative, image=init, strength=strength,
                        num_inference_steps=eff_steps, guidance_scale=eff_guidance, generator=gen,
                    )
                else:
                    result = t2i_pipe(
                        prompt=full, negative_prompt=negative, num_inference_steps=num_steps, guidance_scale=eff_guidance,
                        height=text_h, width=text_w, generator=gen,
                    )
                    
                new_img = result.images[0]
                last_text_image = new_img
                
                # Predictive: lo programma per apparire all'esatto istante della riga
                show_at = max(sync_state.wallclock_for(t_line), time.time())
                generated_indices.add(idx)
                _put_image(new_img, live.crossfade_text, show_at)

            elif mode == "CONTINUOUS_TEXT" and _is_slow_model(loaded_model):
                # modello lento: teniamo l'immagine della riga, niente morphing
                time.sleep(0.1)
                continue

            elif mode == "CONTINUOUS_TEXT":
                # Animazione continua (Breathing / Morphing) guidata dall'audio
                if last_text_image is not None:
                    init = last_text_image.resize((text_w, text_h))
                    # Si parte sempre dall'immagine della riga (ancora), mai dal fotogramma
                    # precedente: rielaborare l'output all'infinito accumula artefatti
                    # (volti doppi, nasi e bocche ripetuti). Strength 0.15 -> 0.35 con l'energia.
                    strength = max(0.15, min(0.35, 0.15 + 0.2 * energy))
                    eff_steps = max(num_steps, int(1.0 / max(strength, 0.05)) + 1)
                    result = i2i_pipe(
                        prompt=full, negative_prompt=negative, image=init, strength=strength,
                        num_inference_steps=eff_steps, guidance_scale=eff_guidance, generator=gen,
                    )
                    new_img = result.images[0]
                    # Crossfade veloce per simulare un video a ~3-5 fps
                    _put_image(new_img, 0.15, 0.0)
                else:
                    # Fallback (non dovrebbe succedere)
                    result = t2i_pipe(
                        prompt=full, negative_prompt=negative, num_inference_steps=num_steps, guidance_scale=eff_guidance,
                        height=text_h, width=text_w, generator=gen,
                    )
                    last_text_image = result.images[0]
                    _put_image(last_text_image, live.crossfade_text, 0.0)

        except Exception as e:
            print(f"[sd] errore generazione {mode}: {type(e).__name__}: {e}")
            if mode == "NEW_TEXT":
                generated_indices.add(idx)
            continue
