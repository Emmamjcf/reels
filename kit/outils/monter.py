#!/usr/bin/env python3
"""Monte un reel vertical 1080x1920 aux couleurs du militant.

Usage : python3 monter.py plan.json

plan.json :
{
  "source": "rush.mp4",                     # vidéo d'origine
  "transcription": "transcription.jsonl",   # sortie de transcrire.py (temps de la source)
  "charte": "charte.json",                  # identité visuelle (voir modeles/charte-exemple.json)
  "morceaux": [[12.4, 31.0], [40.2, 52.8, {"cx": 0.42, "zoom": 1.1}]],
  "accroche": ["QUI PAIE VRAIMENT", "LA *VIE CHÈRE* ?"],
  "corrections": [[14.2, "Rousel", "Roussel"], [20.1, "euh", ""]],
  "sortie": "reel.mp4"
}
- morceaux : passages de la source, en secondes, collés dans l'ordre. Options : cx (centre
  horizontal du cadrage, 0 à 1, 0.5 par défaut), zoom (1 à 1.25).
- accroche : 1 ou 2 lignes ; le mot entre *...* prend la couleur d'accent.
- corrections : [temps dans la source, mot transcrit, mot juste] ; "" supprime le mot.
Les coupes sont prolongées pour ne jamais couper un mot en cours.
"""
import json, os, re, subprocess, sys, tempfile, shutil

W, H = 1080, 1920
ICI = os.path.dirname(os.path.abspath(__file__))


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit("Erreur ffmpeg :\n" + p.stderr[-2000:])
    return p.stdout


def charger_mots(chemin):
    mots = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            ligne = ligne.strip()
            if not ligne:
                continue
            seg = json.loads(ligne)
            for w in seg.get("w", []):
                s, e, t = float(w[0]), float(w[1]), str(w[2]).strip()
                if t:
                    mots.append([s, e, t])
    return mots


def appliquer_corrections(mots, corrections):
    for t, faux, juste in corrections or []:
        meilleur, ecart = None, 1.5
        for m in mots:
            d = abs(m[0] - float(t))
            if m[2].strip(" ,.;:!?") .lower() == faux.strip(" ,.;:!?").lower() or m[2] == faux:
                if d < ecart:
                    meilleur, ecart = m, d
        if meilleur is not None:
            meilleur[2] = juste
    return [m for m in mots if m[2].strip()]


def ajuster_coupes(morceaux, mots):
    """Prolonge chaque fin après le dernier mot entamé, avance chaque début avant le premier."""
    res = []
    for m in morceaux:
        t0, t1 = float(m[0]), float(m[1])
        opts = m[2] if len(m) > 2 and isinstance(m[2], dict) else {}
        for s, e, _ in mots:
            if s < t1 < e:
                t1 = e
            if s < t0 < e:
                t0 = s
        suivants = [s for s, e, _ in mots if s >= t1]
        fin = t1 + 0.35
        if suivants:
            fin = min(fin, max(t1 + 0.05, suivants[0] - 0.02))
        debut = max(0.0, t0 - 0.12)
        res.append((debut, fin, opts))
    # Morceaux qui se suivent dans la source (changement de cadrage sans coupe) :
    # raccord exact, sans recouvrement, pour ne pas répéter de son.
    for k in range(1, len(res)):
        d0, f0, o0 = res[k - 1]
        d1, f1, o1 = res[k]
        if d1 < f0 and d1 > d0:
            r = max(d0, min(f0, d1 + 0.12))
            res[k - 1] = (d0, r, o0)
            res[k] = (r, f1, o1)
    return res


def ass_couleur(hexa, alpha="00"):
    h = hexa.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return "&H%s%s%s%s" % (alpha, b, g, r)


def ass_temps(t):
    t = max(0.0, t)
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return "%d:%02d:%05.2f" % (h, m, s)


def echapper(t):
    return t.replace("\\", "").replace("{", "(").replace("}", ")")


def groupes_sous_titres(mots, max_mots=3, max_car=18):
    groupes, cur = [], []
    for m in mots:
        cur.append(m)
        texte = " ".join(x[2] for x in cur)
        fin_phrase = m[2][-1:] in ".!?,;:"
        if len(cur) >= max_mots or len(texte) >= max_car or fin_phrase:
            groupes.append(cur); cur = []
    if cur:
        groupes.append(cur)
    return groupes


def construire_ass(plan, charte, mots_reel, duree, chemin):
    c = charte.get("couleurs", {})
    accent = c.get("accent", "#D7263D")
    carte = c.get("carte", "#FFFFFF")
    texte_carte = c.get("texte_carte", "#111111")
    st = c.get("sous_titres", "#FFFFFF")
    actif = c.get("mot_actif", "#FFD400")
    pol = charte.get("polices", {})
    p_titre = pol.get("titre", "Anton")
    p_st = pol.get("sous_titres", p_titre)
    maj = charte.get("majuscules", True)
    taille_st = int(charte.get("taille_sous_titres", 78))
    y_st = int(H * float(charte.get("hauteur_sous_titres", 0.70)))

    lignes = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: %d" % W, "PlayResY: %d" % H,
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Carte,%s,88,%s,%s,%s,%s,0,0,0,0,100,100,0,0,3,28,0,8,70,70,130,1" % (
            p_titre, ass_couleur(texte_carte), ass_couleur(texte_carte), ass_couleur(carte), ass_couleur(carte)),
        "Style: CarteLisere,%s,88,%s,%s,%s,%s,0,0,0,0,100,100,0,0,3,%d,0,8,70,70,130,1" % (
            p_titre, "&HFF000000", "&HFF000000", ass_couleur((charte.get("lisere_carte") or carte)), ass_couleur((charte.get("lisere_carte") or carte)), 28 + 9),
        ("Style: ST,%s,%d,%s,%s,%s,%s,0,0,0,0,100,100,1,0,%d,%d,%d,5,60,60,0,1" % (
            p_st, taille_st, ass_couleur(st), ass_couleur(st), ass_couleur(charte["sous_titres_boite"], charte.get("sous_titres_boite_alpha", "00")), ass_couleur(charte["sous_titres_boite"], charte.get("sous_titres_boite_alpha", "00")), 1 if charte.get("sous_titres_forme") == "contour" else (4 if charte.get("sous_titres_boite_alpha", "00") != "00" else 3), int(charte.get("sous_titres_contour", 16)), int(charte.get("sous_titres_ombre", 0))))
        if charte.get("sous_titres_boite") else
        ("Style: ST,%s,%d,%s,%s,%s,%s,0,0,0,0,100,100,1,0,1,7,3,5,60,60,0,1" % (
            p_st, taille_st, ass_couleur(st), ass_couleur(st), ass_couleur("#000000"), ass_couleur("#000000", "80"))),
        "Style: Signature,%s,40,%s,%s,%s,%s,0,0,0,0,100,100,1,0,1,3,0,2,60,60,90,1" % (
            p_st, ass_couleur(st), ass_couleur(st), ass_couleur("#000000"), ass_couleur("#000000", "80")),
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    # Carte d'accroche
    acc = plan.get("accroche") or []
    if acc and not charte.get("carte_png"):
        parts = []
        for l in acc[:2]:
            l = echapper(l.upper() if maj else l)
            l = re.sub(r"\*(.+?)\*", lambda m: "{\\c%s}%s{\\c%s}" % (ass_couleur(accent), m.group(1), ass_couleur(texte_carte)), l)
            parts.append(l)
        if charte.get("lisere_carte"):
            lignes.append("Dialogue: 0,%s,%s,CarteLisere,,0,0,0,,%s" % (ass_temps(0), ass_temps(duree), "\\N".join(re.sub(r"\{[^}]*\}", "", x) for x in parts)))
        lignes.append("Dialogue: 1,%s,%s,Carte,,0,0,0,,%s" % (ass_temps(0), ass_temps(duree), "\\N".join(parts)))
    # Signature (pseudo du compte)
    sig = charte.get("signature")
    if sig:
        lignes.append("Dialogue: 1,%s,%s,Signature,,0,0,0,,%s" % (ass_temps(0), ass_temps(duree), echapper(sig)))
    # Sous-titres mot à mot
    gs = groupes_sous_titres(mots_reel)
    for k, g in enumerate(gs):
        for i, (s, e, _) in enumerate(g):
            fin = g[i + 1][0] if i + 1 < len(g) else e + 0.15
            if i + 1 == len(g) and k + 1 < len(gs):
                fin = min(fin, gs[k + 1][0][0])
            morceaux = []
            for j, (_, _, t) in enumerate(g):
                t = echapper(t.upper() if maj else t)
                if j == i:
                    if charte.get("mot_actif_style") == "souligne":
                        morceaux.append("{\\u1}%s{\\u0}" % t)
                    else:
                        morceaux.append("{\\c%s}%s{\\c%s}" % (ass_couleur(actif), t, ass_couleur(st)))
                else:
                    morceaux.append(t)
            pop = "\\fscx86\\fscy86\\t(0,90,\\fscx100\\fscy100)" if (i == 0 and charte.get("mouvement")) else ""
            lignes.append("Dialogue: 0,%s,%s,ST,,0,0,0,,{\\pos(%d,%d)%s}%s" % (
                ass_temps(s), ass_temps(min(fin, duree)), W // 2, y_st, pop, " ".join(morceaux)))
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")


def carte_png(plan, charte, tmp, y_video):
    """Carte d'accroche arrondie (style sticker), rendue avec PIL. Renvoie chemin, x, y."""
    from PIL import Image, ImageDraw, ImageFont
    c = charte.get("couleurs", {})
    cp = charte["carte_png"]
    police = os.path.join(ICI, "polices", cp.get("fichier_police", "FredokaReelBold.ttf"))
    taille = int(cp.get("taille", 84))
    f = ImageFont.truetype(police, taille)
    lignes = [l.upper() if charte.get("majuscules", True) else l for l in plan["accroche"][:2]]
    def morceaux(l):
        out = []
        for i, part in enumerate(re.split(r"\*(.+?)\*", l)):
            if part:
                out.append((part, c.get("accent") if i % 2 else c.get("texte_carte")))
        return out
    pad_x, pad_y, inter = 56, 34, int(taille * 0.22)
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    larg = [sum(d0.textlength(t, font=f) for t, _ in morceaux(l)) for l in lignes]
    asc, desc = f.getmetrics()
    h_l = asc + desc
    bw = int(max(larg) + 2 * pad_x)
    bh = int(len(lignes) * h_l + (len(lignes) - 1) * inter + 2 * pad_y)
    m = 30
    im = Image.new("RGBA", (bw + 2 * m, bh + 2 * m), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if cp.get("ombre"):
        d.rounded_rectangle([m + 10, m + 12, m + bw + 10, m + bh + 12], radius=int(cp.get("rayon", 44)), fill=cp["ombre"])
    d.rounded_rectangle([m, m, m + bw, m + bh], radius=int(cp.get("rayon", 44)), fill=c.get("carte"))
    y = m + pad_y
    for l, lw in zip(lignes, larg):
        x = m + (bw - lw) / 2
        for t, col in morceaux(l):
            d.text((x, y), t, font=f, fill=col)
            x += d.textlength(t, font=f)
        y += h_l + inter
    rot = float(cp.get("rotation", 0))
    if rot:
        im = im.rotate(rot, resample=Image.BICUBIC, expand=True)
    chemin = os.path.join(tmp, "carte.png")
    im.save(chemin)
    x = (W - im.width) // 2
    y = int(y_video - im.height + int(cp.get("chevauchement", 60)))
    return chemin, x, max(20, y)


def pastilles_png(plan, charte, tmp, y_video):
    """Accroche en pastilles arrondies, une par ligne, couleurs alternées, légèrement décalées."""
    from PIL import Image, ImageDraw, ImageFont
    cp = charte["carte_png"]
    pol = os.path.join(ICI, "polices", cp.get("fichier_police"))
    taille = int(cp.get("taille", 80))
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    while taille > 50 and max(d0.textlength(re.sub(r"\*", "", l), font=ImageFont.truetype(pol, taille)) for l in plan["accroche"][:2]) + 40 > W - 100:
        taille -= 2
    f = ImageFont.truetype(pol, taille)
    couples = cp.get("couleurs_lignes", [["#FF0000", "#FFFFFF"], ["#FFFFFF", "#FF0000"]])
    asc, desc = f.getmetrics()
    pad_x, pad_y = 44, 22
    if not any(cl[0] for cl in couples):
        pad_x, pad_y = 12, 2
    res, hs = [], []
    for k, l in enumerate(plan["accroche"][:2]):
        l = re.sub(r"\*(.+?)\*", r"\1", l)
        fond, texte = couples[k % len(couples)]
        d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        lw = d0.textlength(l, font=f)
        bw, bh = int(lw + 2 * pad_x), asc + desc + 2 * pad_y
        im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if fond:
            d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=bh // 2, fill=fond)
        elif cp.get("ombre_texte"):
            d.text((pad_x + 4, pad_y + 5), l, font=f, fill=tuple(cp["ombre_texte"]) if isinstance(cp["ombre_texte"], list) else cp["ombre_texte"])
        d.text((pad_x, pad_y), l, font=f, fill=texte)
        chemin = os.path.join(tmp, "pastille%d.png" % k)
        im.save(chemin)
        res.append([chemin, bw, bh]); hs.append(bh)
    chev = int(cp.get("chevauchement", 50))
    ecart = -10
    total = sum(hs) + ecart * (len(hs) - 1)
    y = y_video - total + chev
    out, dec = [], int(cp.get("decalage", 40))
    for k, (chemin, bw, bh) in enumerate(res):
        x = (W - bw) // 2 + (-dec if k == 0 else dec)
        x = max(40, min(x, W - bw - 40))
        out.append((chemin, x, max(20, y), 0.1 + 0.18 * k))
        y += bh + ecart
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    plan_path = os.path.abspath(sys.argv[1])
    base = os.path.dirname(plan_path)
    plan = json.load(open(plan_path, encoding="utf-8"))
    p = lambda k: os.path.join(base, plan[k]) if not os.path.isabs(plan[k]) else plan[k]
    charte = json.load(open(p("charte"), encoding="utf-8"))
    source, sortie = p("source"), p("sortie")
    mots = appliquer_corrections(charger_mots(p("transcription")), plan.get("corrections"))
    fus = []
    for m in mots:
        if fus and m[2][:1] in ("'", "’", "-") and m[0] - fus[-1][1] < 0.3:
            fus[-1] = [fus[-1][0], m[1], fus[-1][2] + m[2]]
        else:
            fus.append(list(m))
    mots = fus
    coupes = ajuster_coupes(plan["morceaux"], mots)

    fmt = charte.get("format", "4:5")
    vw, vh = (1080, 1350) if fmt == "4:5" else (W, H)
    y_video = int(charte.get("position_video", (H - vh) // 2)) if fmt == "4:5" else 0
    fonds = charte.get("couleurs", {}).get("fond")

    tmp = tempfile.mkdtemp(prefix="reel-")
    try:
        # 1. Chaque morceau, recadré, au bon format
        liste, mots_reel, t_reel = [], [], 0.0
        info = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height", "-of", "json", source]))["streams"][0]
        sw, sh = info["width"], info["height"]
        for i, (t0, t1, o) in enumerate(coupes):
            zoom = min(1.25, max(1.0, float(o.get("zoom", 1.0))))
            cx = float(o.get("cx", 0.5))
            # boîte au ratio vw/vh dans la source
            bh = sh / zoom
            bw = bh * vw / vh
            if bw > sw:
                bw = sw; bh = bw * vh / vw
            x = min(max(0, cx * sw - bw / 2), sw - bw)
            y = (sh - bh) / 2
            crop = "crop=%d:%d:%d:%d,scale=%d:%d,setsar=1" % (bw, bh, x, y, vw, vh)
            if fmt == "4:5":
                if fonds:
                    vf = ("[0:v]%s[fg];color=c=%s:s=%dx%d:r=30[bg];[bg][fg]overlay=0:%d:shortest=1,fps=30,format=yuv420p" %
                          (crop, fonds, W, H, y_video))
                else:
                    te = charte.get("teinte"); li = charte.get("lisere")
                    fg = crop
                    if li:
                        ep = int(li.get("epaisseur", 10))
                        fg = "%s,scale=%d:%d,pad=%d:%d:%d:%d:color=%s" % (crop, vw - 2*ep, vh - 2*ep, vw, vh, ep, ep, li["couleur"])
                    teinte = ""
                    if te:
                        teinte = ("[bg0];gradients=s=%dx%d:c0=%s:c1=%s:x0=%d:y0=0:x1=%d:y1=%d:d=3600:r=30,format=rgba,colorchannelmixer=aa=%.2f[tt];"
                                  "[bg0][tt]overlay=shortest=1" % (W, H, te["haut"], te["bas"], W//2, W//2, H, float(te.get("opacite", 0.5))))
                    masque = ""
                    if charte.get("arrondi"):
                        mpath = os.path.join(tmp, "masque.png")
                        if not os.path.exists(mpath):
                            from PIL import Image, ImageDraw
                            im = Image.new("L", (vw, vh), 0)
                            ImageDraw.Draw(im).rounded_rectangle([0, 0, vw - 1, vh - 1], radius=int(charte["arrondi"]), fill=255)
                            im.save(mpath)
                        masque = ",format=rgba[fgr];movie=%s,format=gray,loop=-1:1[mk];[fgr][mk]alphamerge" % mpath.replace(":", "\\:")
                    if charte.get("mouvement"):
                        n = int((t1 - t0) * 30) + 5
                        if i == 0:
                            z = "if(lt(on,14),1.14-0.14*(1-pow(1-on/14,3)),1+0.0007*(on-14))"
                        elif i % 2:
                            z = "1.07-0.0007*on"
                        else:
                            z = "1+0.0007*on"
                        fg = ("%s,fps=30,scale=%d:%d,zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=%dx%d:fps=30"
                              % (fg, vw * 2, vh * 2, z, vw, vh))
                    vf = ("[0:v]split[a][b];[a]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,gblur=sigma=40,eq=brightness=-0.12%s[bg];"
                          "[b]%s%s[fg];[bg][fg]overlay=0:%d:shortest=1,fps=30,format=yuv420p" % (W, H, W, H, teinte, fg, masque, y_video))
            else:
                vf = "[0:v]%s,fps=30,format=yuv420p" % crop
            out = os.path.join(tmp, "m%02d.mp4" % i)
            run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", "%.3f" % t0, "-t", "%.3f" % (t1 - t0),
                 "-i", source, "-filter_complex", vf, "-af", "aresample=48000",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out])
            liste.append(out)
            for s, e, t in mots:
                if s >= t0 - 0.01 and e <= t1 + 0.05:
                    mots_reel.append([s - t0 + t_reel, e - t0 + t_reel, t])
            t_reel += t1 - t0
        # 2. Assemblage
        concat = os.path.join(tmp, "concat.txt")
        with open(concat, "w") as f:
            for l in liste:
                f.write("file '%s'\n" % l)
        brut = os.path.join(tmp, "brut.mp4")
        run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", concat, "-c", "copy", brut])
        duree = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", brut]).strip())
        # 3. Textes
        ass = os.path.join(tmp, "textes.ass")
        construire_ass(plan, charte, mots_reel, duree, ass)
        polices = os.path.join(ICI, "polices")
        os.makedirs(polices, exist_ok=True)
        vf = "ass=%s:fontsdir=%s" % (ass.replace(":", "\\:"), polices.replace(":", "\\:"))
        entrees = []
        if charte.get("carte_png") and plan.get("accroche"):
            if charte["carte_png"].get("style") == "pastilles":
                pills = pastilles_png(plan, charte, tmp, y_video)
            else:
                cpng, cx_, cy_ = carte_png(plan, charte, tmp, y_video)
                pills = [(cpng, cx_, cy_, 0.0)]
            chaine, prev = [], "0:v"
            for k, (pp, px, py, dl) in enumerate(pills):
                entrees += ["-loop", "1", "-framerate", "30", "-i", pp]
                chaine.append("[%d:v]format=rgba,fade=t=in:st=%.2f:d=0.25:alpha=1[p%d]" % (k + 1, dl, k))
                chaine.append("[%s][p%d]overlay=x=%d:y='%d+max(0,36*(1-(t-%.2f)/0.3))*gte(t,%.2f)':shortest=1[o%d]" % (prev, k, px, py, dl, dl, k))
                prev = "o%d" % k
            vf = ";".join(chaine) + ";[%s]%s" % (prev, vf)
        run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", brut] + entrees + ["-filter_complex" if entrees else "-vf", vf,
             "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000",
             "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
             "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", sortie])
        taille = os.path.getsize(sortie) / 1e6
        max_mo = float(charte.get("taille_max_mo", 19))  # jsDelivr refuse au-delà de 20 Mo
        if taille > max_mo and not entrees:
            kbps = int(max_mo * 8000 / duree * 0.93) - 160
            run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", brut, "-vf", vf,
                 "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000",
                 "-c:v", "libx264", "-preset", "medium", "-b:v", "%dk" % kbps, "-maxrate", "%dk" % int(kbps * 1.3),
                 "-bufsize", "%dk" % (kbps * 2), "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", sortie])
            taille = os.path.getsize(sortie) / 1e6
        print("OK %s : %.1f s, %.1f Mo" % (sortie, duree, taille))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
