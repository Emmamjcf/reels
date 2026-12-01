#!/usr/bin/env python3
"""Transcrit un audio en français avec les mots horodatés.

Usage : python3 transcrire.py audio.mp3 transcription.jsonl [modele]
Une ligne JSON par segment : {"s": début, "t": texte, "w": [[début, fin, mot], ...]}.
Installer d'abord : pip install -q --break-system-packages faster-whisper
Modèle par défaut : "small" (rapide). "medium" est plus juste mais deux à trois fois plus lent.
"""
import json, sys
from faster_whisper import WhisperModel

if len(sys.argv) < 3:
    sys.exit(__doc__)
audio, sortie = sys.argv[1], sys.argv[2]
modele = sys.argv[3] if len(sys.argv) > 3 else "small"
m = WhisperModel(modele, device="cpu", compute_type="int8")
import subprocess, numpy as np
raw = subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-i",audio,"-f","s16le","-ac","1","-ar","16000","-"],capture_output=True,check=True).stdout
pcm = np.frombuffer(raw, np.int16).astype(np.float32)/32768.0
segments, _ = m.transcribe(pcm, language="fr", word_timestamps=True, vad_filter=True)
with open(sortie, "w", encoding="utf-8") as f:
    for seg in segments:
        w = [[round(x.start, 2), round(x.end, 2), x.word.strip()] for x in (seg.words or [])]
        f.write(json.dumps({"s": round(seg.start, 2), "t": seg.text.strip(), "w": w}, ensure_ascii=False) + "\n")
        f.flush()
print("OK", sortie)
