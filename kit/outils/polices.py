#!/usr/bin/env python3
"""Télécharge une police Google Fonts dans outils/polices/ (là où monter.py la cherche).

Usage : python3 polices.py "Anton" ["Barlow Condensed" ...]
Le nom à mettre dans charte.json est le nom de famille exact (ex. "Barlow Condensed Black"
pour la graisse Black de Barlow Condensed : utiliser le nom affiché par fc-scan).
"""
import os, sys, urllib.request, subprocess

ICI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "polices")
os.makedirs(ICI, exist_ok=True)
STYLES = ["Regular", "Bold", "ExtraBold", "Black", "SemiBold"]

def essayer(url, dest):
    try:
        with urllib.request.urlopen(url, timeout=20) as r, open(dest, "wb") as f:
            f.write(r.read())
        return True
    except Exception:
        return False

for fam in sys.argv[1:] or sys.exit(__doc__):
    slug = fam.lower().replace(" ", "")
    nom = fam.replace(" ", "")
    trouve = []
    for lic in ("ofl", "apache", "ufl"):
        base = "https://raw.githubusercontent.com/google/fonts/main/%s/%s/" % (lic, slug)
        for st in STYLES:
            f = "%s-%s.ttf" % (nom, st)
            if essayer(base + f, os.path.join(ICI, f)):
                trouve.append(f)
        for f in ("%s[wght].ttf" % nom, "%s[wdth,wght].ttf" % nom):
            if essayer(base + urllib.request.quote(f), os.path.join(ICI, f.replace("[", "-").replace("]", "").replace(",", "-"))):
                trouve.append(f)
        if trouve:
            break
    if not trouve:
        print("INTROUVABLE", fam, "(vérifier le nom exact sur fonts.google.com)")
        continue
    for f in os.listdir(ICI):
        if f.lower().startswith(nom.lower()):
            noms = subprocess.run(["fc-scan", "--format", "%{family} | %{style}\n", os.path.join(ICI, f)], capture_output=True, text=True).stdout.strip()
            print("OK", f, "->", noms.replace("\n", " ; "))
