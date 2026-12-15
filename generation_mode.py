"""Decide cosa generare adesso (IDLE / NEW_TEXT / CONTINUOUS_TEXT).

Logica pura, senza torch/diffusers, così è testabile (vedi tests/).
"""


def determine_generation_mode(lyrics: list, synced: bool, pos: float,
                              generated_indices: set,
                              lookahead: float, long_break: float):
    """Ritorna (mode, line_info) dove line_info è (idx, t_line, text) o None.

    - NEW_TEXT: la riga corrente (se non ancora generata) o la prossima riga
      che parte entro `lookahead` secondi. Le righe GIÀ PASSATE non vengono mai
      generate: se il sync salta a metà brano non parte una raffica di immagini
      vecchie.
    - CONTINUOUS_TEXT: animazione della riga corrente.
    - IDLE: niente testi sincronizzati, intro lunga o pausa lunga.
    """
    if not lyrics or not synced:
        return "IDLE", None

    current_idx = -1
    for i, (t, _) in enumerate(lyrics):
        if t <= pos:
            current_idx = i
        else:
            break

    # 1. riga corrente non ancora generata, o prossima riga entro il lookahead
    for i in range(max(0, current_idx), len(lyrics)):
        t, txt = lyrics[i]
        if t - pos >= lookahead and i > current_idx:
            break  # righe ordinate: le successive sono ancora più lontane
        if i not in generated_indices:
            return "NEW_TEXT", (i, t, txt)

    # 2. prima della prima riga → idle in attesa del lookahead
    if current_idx < 0:
        return "IDLE", None

    # 3. pausa troppo lunga prima della prossima riga → idle
    if current_idx + 1 < len(lyrics):
        next_t = lyrics[current_idx + 1][0]
        if next_t - pos > long_break:
            return "IDLE", None

    return "CONTINUOUS_TEXT", (current_idx, lyrics[current_idx][0], lyrics[current_idx][1])
