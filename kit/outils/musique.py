#!/usr/bin/env python3
"""Compose un fond musical original et rythmé (sans paroles, sans droits à payer).

Usage : python3 musique.py sortie.wav [duree_s] [bpm] [graine]
Par défaut : 36 s, 118 BPM. Changer la graine donne des variations (charleston, roulements).
Grosse caisse sur chaque temps, claps sur 2 et 4, charleston en doubles croches,
basse qui pompe en croches et accords Am-F-C-G sur les contretemps.
Le mixage sous la voix (volume, baisse automatique quand la personne parle) se fait dans incruster.py.
"""
import sys, wave
import numpy as np

if len(sys.argv) < 2:
    sys.exit(__doc__)
sortie = sys.argv[1]
dur = float(sys.argv[2]) if len(sys.argv) > 2 else 36.0
bpm = float(sys.argv[3]) if len(sys.argv) > 3 else 118.0
rng = np.random.default_rng(int(sys.argv[4]) if len(sys.argv) > 4 else 3)

sr = 44100
beat = 60 / bpm
n = int(sr * dur)
out = np.zeros(n)


def note(m):
    return 440 * 2 ** ((m - 69) / 12)


def put(sig, t0):
    s0 = int(t0 * sr)
    L = min(len(sig), n - s0)
    if L > 0 and s0 >= 0:
        out[s0:s0 + L] += sig[:L]


def T(d):
    return np.arange(int(d * sr)) / sr


accords = {57: [57, 60, 64, 69], 53: [53, 57, 60, 65], 48: [48, 52, 55, 60], 55: [55, 59, 62, 67]}
prog = [57, 53, 48, 55]
for i in range(int(dur / (4 * beat)) + 1):
    r = prog[i % 4]
    t0 = i * 4 * beat
    for k in range(8):  # basse en croches
        tt = T(beat / 2 * 0.9)
        f = note(r - 12)
        sq = np.sign(np.sin(2 * np.pi * f * tt)) * 0.5 + np.sin(2 * np.pi * f * tt)
        put(0.13 * sq * np.exp(-tt * 6) * np.minimum(1, tt / 0.005), t0 + k * beat / 2)
    for k in (0.5, 1.5, 2.5, 3.5):  # accords sur les contretemps
        tt = T(0.18)
        sig = sum(np.sign(np.sin(2 * np.pi * note(m) * tt)) * 0.3 + np.sin(2 * np.pi * note(m + 12) * tt) * 0.2
                  for m in accords[r])
        put(0.045 * sig * np.exp(-tt * 14), t0 + k * beat)

for b in range(int(dur / beat) + 1):
    t0 = b * beat
    tt = T(0.35)
    put(0.75 * np.sin(2 * np.pi * (45 + 120 * np.exp(-tt * 35)) * tt) * np.exp(-tt * 8), t0)  # grosse caisse
    if b % 4 in (1, 3):  # clap
        tt = T(0.25)
        nz = rng.standard_normal(len(tt))
        clap = sum(np.roll(nz, int(d * sr)) * np.exp(-np.maximum(tt - d, 0) * 25) * (tt >= d) for d in (0, 0.008, 0.016))
        put(0.22 * clap, t0)
    for k in range(4):  # charleston
        tt = T(0.04)
        h = rng.standard_normal(len(tt)) * np.exp(-tt * 90)
        h = np.diff(np.concatenate([[0], h]))
        put((0.09 if k % 2 else 0.05) * h, t0 + k * beat / 4)
    if b % 8 == 7:  # petit roulement toutes les deux mesures
        for k in range(4):
            tt = T(0.08)
            put(0.08 * rng.standard_normal(len(tt)) * np.exp(-tt * 40), t0 + k * beat / 4)

out = np.convolve(out, np.ones(3) / 3, mode="same")
fade = np.ones(n)
fi, fo = int(0.3 * sr), int(2.0 * sr)
fade[:fi] = np.linspace(0, 1, fi)
fade[-fo:] = np.linspace(1, 0, fo)
out = np.tanh(out * fade * 1.5)
out /= np.max(np.abs(out)) * 1.05
st = np.stack([out, np.roll(out, int(0.01 * sr))], 1)
w = wave.open(sortie, "wb")
w.setnchannels(2)
w.setsampwidth(2)
w.setframerate(sr)
w.writeframes((st * 32767).astype(np.int16).tobytes())
w.close()
print("OK", sortie)
