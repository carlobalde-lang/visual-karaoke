"""Supporto Z-Image-Turbo (Tongyi-MAI, Apache 2.0) su GPU da 8 GB.

Il modello originale pesa ~20 GB (transformer 6B + text encoder Qwen3-4B in bf16).
Per farlo stare in 8 GB:
  - transformer: GGUF Q4_K_S pre-quantizzato (~4.7 GB) da jayn7/Z-Image-Turbo-GGUF
  - text encoder: quantizzato a 4 bit (NF4, bitsandbytes) al caricamento (~2.6 GB)
  - sotto i 12 GB di VRAM: model CPU offload (text encoder e transformer si
    alternano in GPU)
Il download totale è ~13 GB (il transformer bf16 da 12 GB NON viene scaricato).

Dipendenze extra: diffusers>=0.36, gguf, bitsandbytes (in requirements.txt).
"""

import torch

ZIMAGE_REPO = "Tongyi-MAI/Z-Image-Turbo"
ZIMAGE_GGUF_REPO = "jayn7/Z-Image-Turbo-GGUF"
ZIMAGE_GGUF_FILE = "z_image_turbo-Q4_K_S.gguf"
# nel repo base il transformer bf16 non serve: scarichiamo solo config, VAE, text encoder, tokenizer
ZIMAGE_IGNORE = ["transformer/*.safetensors", "transformer/*.bin", "*.png", "*.jpg", "*.md"]

ZIMAGE_STEPS = 8          # "9 steps" nel model card = 8 passaggi DiT
ZIMAGE_GUIDANCE = 0.0     # i modelli Turbo vogliono CFG 0


def is_zimage(model_id: str) -> bool:
    return "z-image" in (model_id or "").lower()


def download_zimage(tqdm_class=None) -> tuple:
    """Scarica (o trova in cache) i file necessari. Ritorna (base_dir, gguf_path)."""
    from huggingface_hub import hf_hub_download, snapshot_download
    kwargs = {"tqdm_class": tqdm_class} if tqdm_class else {}
    base_dir = snapshot_download(ZIMAGE_REPO, ignore_patterns=ZIMAGE_IGNORE, **kwargs)
    gguf_path = hf_hub_download(ZIMAGE_GGUF_REPO, ZIMAGE_GGUF_FILE)
    return base_dir, gguf_path


def _compute_dtype():
    # bf16 su Ampere (RTX 30) e successive, fp16 su Turing (RTX 20)
    if torch.cuda.is_available() and torch.cuda.is_bf16_supported():
        return torch.bfloat16
    return torch.float16


def load_zimage_pipeline():
    """Ritorna la pipeline text2image Z-Image pronta all'uso."""
    try:
        from diffusers import ZImagePipeline, ZImageTransformer2DModel, GGUFQuantizationConfig
        from diffusers.quantizers import PipelineQuantizationConfig
    except ImportError as e:
        raise RuntimeError(
            "Z-Image richiede diffusers>=0.36: lancia `pip install -r requirements.txt`"
        ) from e

    dtype = _compute_dtype()
    print("[z-image] download/cache dei file (~13 GB la prima volta)...")
    base_dir, gguf_path = download_zimage()

    print(f"[z-image] carico transformer GGUF {ZIMAGE_GGUF_FILE} ({dtype})...")
    transformer = ZImageTransformer2DModel.from_single_file(
        gguf_path,
        quantization_config=GGUFQuantizationConfig(compute_dtype=dtype),
        config=base_dir,
        subfolder="transformer",
        torch_dtype=dtype,
    )

    print("[z-image] carico text encoder Qwen3-4B a 4 bit (NF4)...")
    quant = PipelineQuantizationConfig(
        quant_backend="bitsandbytes_4bit",
        quant_kwargs={
            "load_in_4bit": True,
            "bnb_4bit_quant_type": "nf4",
            "bnb_4bit_compute_dtype": dtype,
        },
        components_to_quantize=["text_encoder"],
    )
    pipe = ZImagePipeline.from_pretrained(
        base_dir, transformer=transformer, quantization_config=quant, torch_dtype=dtype,
    )

    vram_gb = torch.cuda.get_device_properties(0).total_memory / 1024 ** 3
    if vram_gb < 12:
        print(f"[z-image] {vram_gb:.1f} GB VRAM: attivo model CPU offload")
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cuda")
    return pipe
