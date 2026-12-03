#!/usr/bin/env python3
"""Finitions d'un reel monté : photos des personnes citées et musique de fond sous la voix.

Usage : python3 incruster.py finitions.json

finitions.json :
{
  "video": "reel.mp4",                 # sortie de monter.py
  "musique": "fond.wav",               # sortie de musique.py (facultatif)
  "volume_musique": 0.30,              # la musique baisse toute seule quand la personne parle
  "photos": [                          # facultatif : photos FOURNIES par la personne
    {"fichier": "lepen.jpg", "recadrage": [760, 200, 1660, 1357], "debut": 16.40, "fin": 18.56},
    {"fichier": "macron.jpg", "recadrage": [0, 20, 415, 560], "debut": 18.55, "fin": 20.60, "avec_precedente": true}
  ],
  "sortie": "final.mp4"
}
- Les temps sont ceux du reel monté (repérés en retranscrivant le reel avec transcrire.py) :
  la photo apparaît sur le nom prononcé.
- Traitement identique pour tout le monde : noir et blanc contrasté, coins arrondis, ombre douce.
  Une photo seule est grande et centrée ; "avec_precedente" la place à côté de la précédente,
  les deux à la même taille, sur toute la largeur.
- Ne jamais aller chercher soi-même des photos de personnalités sur internet : seulement celles
  que la personne envoie.
"""
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

W, H = 1080, 1920
if len(sys.argv) < 2:
    sys.exit(__doc__)
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
dossier = os.path.dirname(os.path.abspath(sys.argv[1]))


def carte(chemin, boite, taille, r=48):
    im = Image.open(chemin).convert("RGB")
    if boite:
        im = im.crop(tuple(boite))
    im = ImageOps.fit(im, taille, Image.LANCZOS)
    g = ImageEnhance.Contrast(ImageOps.grayscale(im)).enhance(1.25)
    im = Image.merge("RGB", (g, g, g)).convert("RGBA")
    m = Image.new("L", taille, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, taille[0] - 1, taille[1] - 1], r, fill=255)
    im.putalpha(m)
    return im


def poser(fond, im, x, y):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.putalpha(im.split()[3].point(lambda a: a * 0.45))
    fond.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)), (x + 8, y + 14))
    fond.alpha_composite(im, (x, y))


calques = []
photos = cfg.get("photos", [])
for i, p in enumerate(photos):
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if p.get("avec_precedente") and i > 0:
        t = (480, 617)
        poser(c, carte(photos[i - 1]["fichier"], photos[i - 1].get("recadrage"), t), 40, 360)
        poser(c, carte(p["fichier"], p.get("recadrage"), t), W - 40 - t[0], 360)
    else:
        t = (640, 823)
        poser(c, carte(p["fichier"], p.get("recadrage"), t), (W - t[0]) // 2, 330)
    chemin = os.path.join(dossier, "_calque%d.png" % i)
    c.save(chemin)
    calques.append((chemin, float(p["debut"]), float(p["fin"])))

cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", cfg["video"]]
for chemin, d, f in calques:
    cmd += ["-loop", "1", "-framerate", "30", "-t", "%.2f" % (f - d + 0.5), "-i", chemin]
fc, v = [], "0:v"
for k, (_, d, f) in enumerate(calques):
    fc.append("[%d]format=rgba,fade=in:st=0:d=0.15:alpha=1,fade=out:st=%.2f:d=0.15:alpha=1,setpts=PTS+%.2f/TB[c%d]"
              % (k + 1, max(0.2, f - d - 0.15), d, k))
    fc.append("[%s][c%d]overlay=0:0:enable='between(t,%.2f,%.2f)':eof_action=pass[v%d]" % (v, k, d, f, k))
    v = "v%d" % k
if cfg.get("musique"):
    cmd += ["-i", cfg["musique"]]
    mi = len(calques) + 1
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                cfg["video"]], capture_output=True, text=True).stdout.strip())
    fc.append("[0:a]asplit[voix][sc];[%d:a]volume=%.2f,afade=t=out:st=%.2f:d=2[mus];"
              "[mus][sc]sidechaincompress=threshold=0.05:ratio=3:attack=15:release=300[musd];"
              "[voix][musd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"
              % (mi, float(cfg.get("volume_musique", 0.30)), max(0, dur - 2)))
    amap, acodec = "[a]", ["-c:a", "aac", "-b:a", "160k"]
else:
    amap, acodec = "0:a", ["-c:a", "copy"]
if fc and v != "0:v":
    cmd += ["-filter_complex", ";".join(fc), "-map", "[%s]" % v]
elif fc:
    cmd += ["-filter_complex", ";".join(fc), "-map", "0:v"]
else:
    cmd += ["-map", "0:v"]
cmd += ["-map", amap, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"] + acodec
cmd += ["-movflags", "+faststart", cfg.get("sortie", "final.mp4")]
p = subprocess.run(cmd, capture_output=True, text=True)
if p.returncode != 0:
    sys.exit("Erreur ffmpeg :\n" + p.stderr[-2000:])
print("OK", cfg.get("sortie", "final.mp4"))
