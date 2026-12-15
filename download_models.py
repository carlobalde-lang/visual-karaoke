"""Pre-download dei modelli AI in cache HuggingFace.

Lanciato da start.bat la prima volta. Evita di scaricare ~3 GB al primo lancio dell'app.
"""

import os
import sys

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"


def main():
    try:
        print("Pre-download SD-Turbo (Stable Diffusion Turbo)... ~3 GB")
        from diffusers import AutoPipelineForText2Image
        import torch

        pipe = AutoPipelineForText2Image.from_pretrained(
            "stabilityai/sd-turbo",
            torch_dtype=torch.float16,
            variant="fp16",
        )
        del pipe
        print("\n✓ SD-Turbo pronto in cache locale.")
        return 0
    except Exception as e:
        print(f"\n⚠ Errore durante il pre-download: {type(e).__name__}: {e}")
        print("Il primo lancio dell'app dovrà scaricare i modelli (non è grave).")
        return 1


if __name__ == "__main__":
    sys.exit(main())
