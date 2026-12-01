#!/usr/bin/env python3
"""Affiche la transcription lisible, ou les mots horodatés d'un passage.

Usage : python3 mots.py transcription.jsonl            -> une ligne par segment (m:ss texte)
        python3 mots.py transcription.jsonl 312 345    -> chaque mot avec son début et sa fin
"""
import json, sys

if len(sys.argv) < 2:
    sys.exit(__doc__)
segs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
if len(sys.argv) == 2:
    for s in segs:
        print("%d:%02d %s" % (s["s"] // 60, s["s"] % 60, s["t"]))
else:
    a, b = float(sys.argv[2]), float(sys.argv[3])
    for s in segs:
        for d, f, w in s.get("w", []):
            if a <= d <= b:
                print("%.2f-%.2f %s" % (d, f, w))
