import threading
from huggingface_hub import snapshot_download
from tqdm.auto import tqdm
from sync_state import sync_state

def make_tqdm_with_callback(callback):
    class CustomTqdm(tqdm):
        def update(self, n=1):
            super().update(n)
            if self.total:
                callback(self.n, self.total)
    return CustomTqdm

def _download_thread(model_id):
    sync_state.is_downloading = True
    sync_state.download_progress = 0.0
    sync_state.download_status = f"Inizializzazione {model_id}..."
    sync_state.new_model_ready = False
    
    def progress_callback(n, total):
        sync_state.download_progress = n / total
        sync_state.download_status = f"Scaricando: {n / total * 100:.1f}%"

    try:
        print(f"[model_manager] Avvio download {model_id}...")
        # snapshot_download scarica l'intero repository.
        # I modelli Diffusers sono strutturati come cartelle, quindi questo è corretto.
        from zimage import is_zimage, download_zimage
        if is_zimage(model_id):
            # solo config/VAE/text encoder + transformer GGUF 4 bit (~13 GB invece di ~33)
            download_zimage(tqdm_class=make_tqdm_with_callback(progress_callback))
        else:
            snapshot_download(
                repo_id=model_id,
                tqdm_class=make_tqdm_with_callback(progress_callback)
            )
        sync_state.download_status = "Download completato!"
        sync_state.new_model_ready = True
        print(f"[model_manager] Download completato per {model_id}")
    except Exception as e:
        sync_state.download_status = f"Errore: {str(e)}"
        print(f"[model_manager] Errore durante il download di {model_id}: {e}")
    finally:
        sync_state.is_downloading = False

def start_model_download(model_id):
    """Avvia il download del modello in un thread separato."""
    if sync_state.is_downloading:
        print("[model_manager] Un download è già in corso.")
        return False
    
    threading.Thread(target=_download_thread, args=(model_id,), daemon=True).start()
    return True
