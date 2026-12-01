#!/usr/bin/env python3
"""Planche de contrôle : 6 images d'un reel côte à côte, pour vérifier d'un coup d'œil
la carte d'accroche, le cadrage et les sous-titres.

Usage : python3 planche.py reel.mp4 planche.jpg
"""
import subprocess, sys

if len(sys.argv) != 3:
    sys.exit(__doc__)
src, out = sys.argv[1], sys.argv[2]
d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", src],
                         capture_output=True, text=True).stdout.strip())
pas = d / 7
vf = "fps=1/%.3f,scale=360:640,tile=6x1:padding=8:color=white" % pas
subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", "%.2f" % (pas / 2), "-i", src,
                "-vf", vf, "-frames:v", "1", "-q:v", "4", out], check=True)
print("OK", out)
