# Visual Lyrics — Karaoke edition

Approccio completamente diverso dalle altre versioni:

1. **Riconosce la canzone** che sta suonando con Shazam
2. **Scarica i testi sincronizzati** (formato LRC con timestamp) da LRClib
3. **Mostra i testi stile karaoke**: riga corrente evidenziata e piena, righe precedenti molto trasparenti, future semi-trasparenti
4. **Genera visual AI** sulla riga di testo attualmente cantata
5. **Visual reattivi alla musica** come nelle altre versioni
6. **Due finestre separate**:
   - finestra **visual** ridimensionabile a piacere (anche fullscreen)
   - finestra **controlli** Tkinter con tutti i pulsanti + campo di **prompt di stile personalizzato**

> Niente trascrizione neurale → testi **perfetti** (sono quelli ufficiali) ma serve **rete internet** e **una canzone riconoscibile**.

## Quick start (la prima volta su un PC nuovo)

1. Copia questa cartella ovunque sul tuo PC (es. desktop, Documenti…)
2. **Doppio click su `start.bat`**
3. Al primo lancio installa dipendenze + scarica modelli AI (~6 GB totali). Dura 10-20 min a seconda della rete
4. Dai lanci successivi `start.bat` parte direttamente in qualche secondo

**Prerequisiti che lo script controlla automaticamente:**
- Python 3.10+ (suggerisce il download se manca)
- Driver NVIDIA + GPU CUDA (avvisa se manca, l'app non gira senza)

Se lo script non trova Python ti dice esattamente cosa fare. La maggior parte degli errori sul portatile nuovo dipende dall'**alias del Microsoft Store** che intercetta `python.exe` — si disabilita da Impostazioni → App → Impostazioni app avanzate → Alias di esecuzione dell'app.

## Setup manuale (alternativa per utenti avanzati)

```powershell
cd C:\visual-lyrics-karaoke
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
  └─ ogni 30 s manda 12 s a Shazam
       └─ identifica canzone → cerca LRClib
              └─ scarica testi sincronizzati LRC
                     └─ sync engine traccia la riga corrente in tempo reale
                            ├─ display: karaoke con riga evidenziata
                            └─ SD-Turbo: genera immagine dalla riga corrente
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

Quando Shazam riconosce la canzone, il sync iniziale è una stima — quasi sempre **sbagliato di qualche secondo** perché Shazam non ci dice in che punto della canzone siamo. Per allineare:

1. Guarda la riga gialla evidenziata: dovrebbe essere quella che senti cantata
2. Se è sfasata di pochi secondi, premi `← / →` per aggiustare
3. Se è sfasata di righe intere, premi `↑ / ↓` per spostarti, poi `SPACE` quando senti la riga giusta partire

**Trucco:** prima che parta un nuovo verso, premi `SPACE` esattamente all'inizio della parola. Da quel momento il sync è perfetto fino al prossimo cambio canzone.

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

- **Internet obbligatorio**: Shazam e LRClib sono entrambi servizi network.
- **Copertura LRClib**: ~80-90% sulle canzoni popolari. Su brani indie/locali può non trovare nulla. In quel caso vedi solo "nessun testo trovato" e l'AI gira in modalità idle astratta.
- **Sync iniziale impreciso**: Shazam non ritorna l'offset nel brano. Devi premere `SPACE` per allineare.
- **Solo canzoni "fingerprintabili"**: cover/live/mashup spesso non riconosciute. Musica strumentale viene riconosciuta ma senza testi.
- **Identificazione fallita**: se Shazam non trova match, rimane in idle e ritenterà tra 30 s.

## Differenza con le altre versioni

| Versione | Approccio testi | Multilingua | Quando usare |
|----|----|----|----|
| `visual-lyrics` | Whisper small (trascrive) | Sì | Test rapido |
| `visual-lyrics-precise` | Whisper large-v3 | Sì | Trascrizione precisa |
| `visual-lyrics-demucs` | Demucs + Whisper | Sì | Massima accuratezza ASR |
| `visual-lyrics-karaoke` (questa) | **Shazam + LRClib** | Sì | **Testi PERFETTI se canzone riconoscibile** |
