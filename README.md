# Visual Lyrics — Karaoke edition

Approccio completamente diverso dalle altre versioni:

1. **Riconosce la canzone** che sta suonando: legge titolo e posizione esatta da Windows (Spotify, browser, ecc.), oppure usa Shazam
2. **Scarica i testi sincronizzati** (formato LRC con timestamp) da LRClib
3. **Mostra i testi stile karaoke**: riga corrente evidenziata e piena, righe precedenti molto trasparenti, future semi-trasparenti
4. **Genera visual AI** sulla riga di testo attualmente cantata
5. **Visual reattivi alla musica** come nelle altre versioni
6. **Registra un video** (opzionale) della finestra visual con audio, un `.mp4` per canzone
7. **Due finestre separate**:
   - finestra **visual** ridimensionabile a piacere (anche fullscreen)
   - finestra **controlli** Tkinter con tutti i pulsanti + campo di **prompt di stile personalizzato**

> Niente trascrizione neurale → testi **perfetti** (sono quelli ufficiali) ma serve **rete internet** e **una canzone riconoscibile**.

## Aggiornare dal repository GitHub

Il codice è su GitHub (`carlobalde-lang/visual-karaoke`). Le impostazioni personali (`user_settings.json`), i modelli (`models/`) e i video (`videos/`) non sono nel repository.

## Quick start (la prima volta su un PC nuovo)

1. Copia questa cartella ovunque sul tuo PC (es. desktop, Documenti…)
2. **Doppio click su `start.bat`**
3. Al primo lancio installa dipendenze (~3 GB) + scarica SD-Turbo (~3 GB). Dura 10-20 min a seconda della rete
4. Dai lanci successivi `start.bat` parte direttamente in qualche secondo

**Prerequisiti che lo script controlla automaticamente:**
- Python 3.10+ (suggerisce il download se manca)
- Driver NVIDIA + GPU CUDA (avvisa se manca, l'app non gira senza)
- **ffmpeg** nel PATH, solo per la registrazione video (`winget install ffmpeg`)

Se lo script non trova Python ti dice esattamente cosa fare. La maggior parte degli errori sul portatile nuovo dipende dall'**alias del Microsoft Store** che intercetta `python.exe` — si disabilita da Impostazioni → App → Impostazioni app avanzate → Alias di esecuzione dell'app.

## Setup manuale (alternativa per utenti avanzati)

```powershell
cd C:\percorso\visual-karaoke
pip install -r requirements.txt
python download_models.py   # opzionale: pre-scarica SD-Turbo
python main.py
```

Installa:
- **shazamio** (~10 MB) — client reverse-engineered di Shazam, gratis
- **soundfile** — encode WAV in memoria per Shazam
- **requests** — chiamate a LRClib
- **diffusers + torch CUDA** (~3 GB) — SD-Turbo

SD-Turbo è già in cache se hai usato le altre versioni.

## Pipeline a runtime

```
audio loopback (16 kHz mono)
  ├─ FFT/beat detection → visual reattivi (bassi, alti, beat zoom, color tint)
  └─ riconoscimento canzone
       ├─ 1) Windows Media Session: titolo + posizione esatta (ogni 1 s)
       └─ 2) altrimenti Shazam ogni 30 s (12 s di audio) + auto-sync dall'offset
              └─ LRClib → testi sincronizzati LRC
                     └─ sync engine traccia la riga corrente in tempo reale
                            ├─ display: karaoke con riga/parola evidenziata
                            ├─ Stable Diffusion: immagine dalla riga corrente
                            │    (pre-generata e mostrata all'istante giusto)
                            └─ registrazione video (opzionale), un file per canzone
```

**Latenza:**
- Prima identificazione: ~5–10 s dopo l'avvio
- Aggiornamento immagine sulla riga: ~0.5 s
- Cambio canzone: detection entro 30 s, poi ~2 s per scaricare testi

## Comandi a runtime

| Tasto | Funzione |
|-------|----------|
| `F`   | Fullscreen on/off |
| `L`   | Mostra/nascondi testi e info |
| `I`   | Pannello info |
| `S` / `Shift+S` | Prossimo / precedente preset di stile |
| **`SPACE`** | **Re-sync: dice "ora siamo all'inizio della riga in evidenza"** |
| **`← / →`** | **Aggiusta sync di −/+ 0.5 s senza saltare riga** |
| **`↑ / ↓`** | **Salta alla riga precedente / successiva** |
| `H`   | Mostra di nuovo il pannello scorciatoie |
| `ESC` | Esci |

### Workflow di sync

- **Con Spotify/browser/app che parlano con Windows** la posizione arriva dal sistema operativo ed è già esatta: il karaoke si mette anche in pausa con la musica.
- **Con Shazam** l'auto-sync usa l'offset del match e si ricorregge ogni 30 s.

In entrambi i casi puoi correggere a mano: `← / →` sposta di 0.5 s, `↑ / ↓` salta di una riga, `SPACE` dice "ora siamo all'inizio della riga evidenziata". La correzione manuale **resta valida fino al cambio canzone** e si somma al sync automatico (non viene più annullata dopo 1 s o 30 s).

## Registrazione video

Nel pannello controlli, sezione **🎬 Registrazione video**, attiva *Registra video* (all'avvio è sempre spenta, anche se l'avevi attivata la volta prima). Ogni canzone diventa un file `videos/video_<data>_<artista - titolo>.mp4` con l'audio catturato. La registrazione:
- non cambia la risoluzione delle immagini generate (lo slider imposta solo la larghezza del video, 640–1920 px)
- resta sincronizzata anche se qualche frame si perde
- alla chiusura dell'app l'ultimo video viene salvato prima di uscire
- registrazioni sotto i 3 s vengono scartate; cartelle `tmp_*` orfane vengono pulite all'avvio

## Modelli

Dal pannello scegli il modello (SD-Turbo, SDXL Turbo, LCM, SDXS, SDXL Lightning, Z-Image Turbo…) o metti file `.safetensors` SDXL in `models/custom/` e LoRA di stile in `models/loras/`. Il modello scelto viene ricordato al riavvio. Al cambio modello quello vecchio viene tolto dalla VRAM prima di caricare il nuovo; se il nuovo non si carica si torna al precedente.

### Z-Image Turbo (qualità)

[Z-Image-Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo) (Alibaba Tongyi, Apache 2.0) dà immagini nettamente migliori di SD/SDXL ma è più lento: un'immagine per riga invece dell'animazione continua. Per stare in 8 GB di VRAM usa il transformer GGUF a 4 bit ([jayn7/Z-Image-Turbo-GGUF](https://huggingface.co/jayn7/Z-Image-Turbo-GGUF), Q4_K_S) e il text encoder Qwen3-4B quantizzato a 4 bit, con CPU offload sotto i 12 GB. Primo download ~13 GB. Selezionandolo, guidance va a 0 e gli step a 8.

## Test

```powershell
python -m unittest discover tests
```

Testano parsing LRC, sync manuale/automatico e la scelta della riga da generare (non serve la GPU).

## Configurazione

In [config.py](config.py):

| Parametro | Effetto |
|----|----|
| `SHAZAM_INTERVAL_SECONDS` | Ogni quanti secondi tentare un'identificazione (default 30) |
| `SHAZAM_AUDIO_SECONDS` | Quanti secondi mandare a Shazam (12 è ottimo) |
| `LYRIC_LINES_BEFORE/AFTER` | Quante righe mostrare prima/dopo la corrente |
| `LYRIC_HIGHLIGHT_COLOR` | Colore della riga corrente (default giallo) |
| `MANUAL_OFFSET_STEP` | Quanti secondi sposta ogni pressione di freccia |
| `STYLE_PRESETS` | Aggiungi i tuoi stili come negli altri progetti |

## Limitazioni

- **Internet obbligatorio**: Shazam e LRClib sono servizi online.
- **Copertura LRClib**: ~80-90% sulle canzoni popolari. Su brani indie/locali può non trovare nulla: in quel caso l'AI gira in modalità idle astratta.
- **Solo canzoni "fingerprintabili"** in modalità Shazam: cover/live/mashup spesso non riconosciute.
- **Solo Windows + GPU NVIDIA** (loopback WASAPI, Media Session, CUDA).

## Differenza con le altre versioni

| Versione | Approccio testi | Multilingua | Quando usare |
|----|----|----|----|
| `visual-lyrics` | Whisper small (trascrive) | Sì | Test rapido |
| `visual-lyrics-precise` | Whisper large-v3 | Sì | Trascrizione precisa |
| `visual-lyrics-demucs` | Demucs + Whisper | Sì | Massima accuratezza ASR |
| `visual-lyrics-karaoke` (questa) | **Windows Media / Shazam + LRClib** | Sì | **Testi PERFETTI se canzone riconoscibile** |
