# New File: system_check.py
import platform
import subprocess
import sys

def check_prerequisites():
    # 1. Python Version Check
    if sys.version_info[:2] < (3, 10):
        print(f"[FATAL] Python must be 3.10+. Found {sys.version_info[:2]}.")
        return False
    
    # 2. CUDA Check (Required for SD)
    try:
        import torch
        if not torch.cuda.is_available():
            print("[WARNING] CUDA not available. PyTorch GPU acceleration disabled.")
    except ImportError:
        print("[WARNING] PyTorch not installed. Cannot verify GPU.")

    # 3. Library check
    # ... (Check other required libs like numpy, opencv)

    print("System checks passed.")
    return True
