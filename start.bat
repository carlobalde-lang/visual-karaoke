@echo off
setlocal enabledelayedexpansion
title Visual Lyrics Karaoke
cd /d "%~dp0"

echo ================================================
echo   Visual Lyrics Karaoke
echo ================================================
echo.

REM ---------- Cerca Python valido ----------
set PY=
where python >nul 2>nul
if !errorlevel! equ 0 (
    python -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3,10) else 1)" 1>nul 2>nul
    if !errorlevel! equ 0 (
        set PY=python
    )
)

if "!PY!"=="" (
    where py >nul 2>nul
    if !errorlevel! equ 0 (
        py -3.12 -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3,10) else 1)" 1>nul 2>nul
        if !errorlevel! equ 0 (
            set PY=py -3.12
        ) else (
            py -3 -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3,10) else 1)" 1>nul 2>nul
            if !errorlevel! equ 0 (
                set PY=py -3
            )
        )
    )
)

if "!PY!"=="" (
    echo.
    echo [X] Python 3.10+ non trovato sul sistema.
    echo.
    echo Cosa fare:
    echo   1^) Vai su https://www.python.org/downloads/
    echo   2^) Scarica Python 3.12 ^(Windows installer 64-bit^)
    echo   3^) Durante l'installazione SPUNTA "Add python.exe to PATH"
    echo   4^) Se Python era gia' installato, disabilita l'alias del Microsoft Store:
    echo      Impostazioni -^> App -^> Impostazioni app avanzate -^> Alias di esecuzione dell'app
    echo      e disattiva "python.exe" e "python3.exe"
    echo.
    pause
    exit /b 1
)

echo [OK] Python trovato:
!PY! --version
echo.

REM ---------- Ambiente Python dedicato (.venv) ----------
REM L'app installa le sue librerie in .venv dentro questa cartella, cosi' non
REM cambia i pacchetti globali usati da altri programmi. --system-site-packages
REM riusa torch/CUDA gia' installati (niente download da 3 GB) ma tutto quello
REM che l'app aggiorna o aggiunge finisce SOLO in .venv.
if not exist ".venv\Scripts\python.exe" (
    echo Creo l'ambiente Python dedicato in .venv ...
    !PY! -m venv --system-site-packages .venv
    if !errorlevel! neq 0 (
        echo [X] Impossibile creare .venv
        pause
        exit /b 1
    )
)
set PY=".venv\Scripts\python.exe"
echo [OK] Uso l'ambiente dedicato .venv
echo.

REM ---------- Verifica GPU NVIDIA ----------
where nvidia-smi >nul 2>nul
if !errorlevel! neq 0 (
    echo [!] ATTENZIONE: nvidia-smi non trovato. Probabilmente non hai driver NVIDIA.
    echo     L'app gira solo con GPU NVIDIA + CUDA.
    echo     Scarica driver da https://www.nvidia.com/drivers
    echo.
    echo Premi un tasto per continuare comunque, o chiudi la finestra.
    pause >nul
)

REM ---------- Verifica dipendenze ----------
echo Verifico dipendenze Python...
!PY! -c "import pygame, shazamio, torch, soundcard, soundfile, winsdk, customtkinter, gguf, bitsandbytes; from diffusers import ZImagePipeline" 1>nul 2>nul
if !errorlevel! neq 0 (
    echo.
    echo Prima esecuzione: installo tutte le dipendenze ^(~3 GB di download^)
    echo Questo passaggio dura 5-15 minuti, prendi un caffe'.
    echo.
    !PY! -m pip install --upgrade pip
    !PY! -m pip install -r requirements.txt
    if !errorlevel! neq 0 (
        echo.
        echo [X] Errore durante l'installazione dipendenze.
        echo     Verifica la connessione internet e rilancia.
        pause
        exit /b 1
    )
    echo.
    echo [OK] Dipendenze installate.
    echo.

    echo Pre-download dei modelli AI ^(~3 GB^)...
    !PY! download_models.py
    echo.
) else (
    echo [OK] Dipendenze gia' installate.
)

echo.
echo ================================================
echo   Avvio Visual Lyrics Karaoke
echo ================================================
echo.

!PY! main.py
set EXITCODE=!errorlevel!

if !EXITCODE! neq 0 (
    echo.
    echo [X] L'app si e' chiusa con errore ^(codice !EXITCODE!^).
    echo     Vedi sopra per i dettagli.
    pause
)

endlocal
