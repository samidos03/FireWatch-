"""Mini tableau de bord sur l'écran Waveshare 3.5inch RPi LCD (F) (ST7796S, SPI, 320x480).

Le pilote du noyau (dtoverlay=mipi-dbi-spi ...) crée un framebuffer /dev/fbN ;
ce module y dessine chaque seconde l'état de FireWatch (pas besoin de bureau ni de navigateur).
"""
import functools
import glob
import os
import threading
import time

from PIL import Image, ImageDraw, ImageFont

VERT, ROUGE, FOND, CARTE, TEXTE, GRIS = (31, 138, 76), (214, 40, 40), (16, 24, 19), (32, 44, 36), (240, 244, 240), (150, 165, 155)
POLICE = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
POLICE_G = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


@functools.lru_cache(maxsize=None)                    # polices chargées une seule fois (plus rapide)
def police(taille, gras=False):
    try:
        return ImageFont.truetype(POLICE_G if gras else POLICE, taille)
    except OSError:
        return ImageFont.load_default(size=taille)


def trouver_framebuffer():
    """Renvoie (périphérique, largeur, hauteur, bits, stride) du framebuffer de l'écran SPI."""
    for dossier in sorted(glob.glob("/sys/class/graphics/fb*")):
        try:
            nom = open(dossier + "/name").read().strip().lower()
            l, h = map(int, open(dossier + "/virtual_size").read().split(","))
            bits = int(open(dossier + "/bits_per_pixel").read())
            stride = int(open(dossier + "/stride").read())
        except (OSError, ValueError):
            continue
        if "mipi" in nom or "st7796" in nom or sorted((l, h)) == [320, 480]:
            return "/dev/" + os.path.basename(dossier), l, h, bits, stride
    return None


def temp_tuile(e):
    """Température (et humidité si le gaz occupe la 2e tuile)."""
    t = f"{e['temperature']:.1f}°C" if e.get("temperature") is not None else "--"
    chaud = e.get("temperature") is not None and e["temperature"] >= e["seuil_temp"]
    if (e.get("gaz") or {}).get("actif") and e.get("humidite") is not None:
        return (f"Temp. / hum. {e['humidite']:.0f}%", t, chaud)
    return ("Température", t, chaud)


def gaz_tuile(e):
    """2e tuile : gaz MQ-2 s'il est branché, sinon l'humidité."""
    g = e.get("gaz") or {}
    if g.get("actif"):
        lab = "Gaz (chauffe)" if g.get("chauffe") else "Gaz MQ-2"
        return (lab, str(g["valeur"]) if g.get("chauffe") else f"+{g.get('hausse', 0)}", bool(g.get("alerte")))
    h = f"{e['humidite']:.0f} %" if e.get("humidite") is not None else "--"
    return ("Humidité", h, False)


def ia_tuile(e):
    """4e tuile : scores de l'IA caméra si elle tourne, sinon le nombre d'alertes."""
    ia = e.get("ia") or {}
    if ia.get("actif"):
        return ("IA feu/fumée", f"{ia['feu']}/{ia['fumee']}%", bool(ia.get("feu_ok") or ia.get("fumee_ok")))
    return ("Alertes", str(e["alertes"]), False)


def dessiner(e, photos):
    """Image 320x480 (portrait) du tableau de bord."""
    img = Image.new("RGB", (320, 480), FOND)
    d = ImageDraw.Draw(img)
    feu = e["feu"]
    clignote = feu and int(time.time() * 2) % 2

    d.rectangle((0, 0, 319, 44), fill=VERT)
    d.text((10, 10), "FIREWATCH", font=police(22, True), fill="white")
    d.text((310, 14), e["heure"], font=police(17), fill="white", anchor="ra")

    couleur = (150, 20, 20) if clignote else ROUGE if feu else VERT
    titre = "FEU !" if feu else "NORMAL"
    if not feu and e.get("risque") == 2:
        couleur, titre = (232, 115, 12), "DANGER"
    elif not feu and e.get("risque") == 1:
        couleur, titre = (200, 150, 0), "PRÉ-ALERTE"
    d.rounded_rectangle((8, 54, 311, 140), 12, fill=couleur)
    d.text((160, 82), titre, font=police(30, True), fill="white", anchor="mm")
    detail = f"depuis {e['depuis']}" if feu and e.get("depuis") else ((e.get("niveau") or "").split(" : ", 1)[-1][:30] if titre in ("PRÉ-ALERTE", "DANGER") else e["zone"])
    d.text((160, 120), detail, font=police(15), fill="white", anchor="mm")

    tuiles = [temp_tuile(e), gaz_tuile(e), ("Flamme", "OUI" if e["flamme"] else "non", e["flamme"]), ia_tuile(e)]
    for i, (lab, val, alerte) in enumerate(tuiles):
        x, y = 8 + (i % 2) * 156, 150 + (i // 2) * 74
        d.rounded_rectangle((x, y, x + 147, y + 66), 10, fill=(90, 25, 25) if alerte else CARTE)
        d.text((x + 10, y + 7), lab, font=police(13), fill=GRIS)
        d.text((x + 10, y + 26), val, font=police(26, True), fill=(255, 120, 120) if alerte else TEXTE)

    d.text((10, 302), "Dernière photo" + (f"  {e['photo_heure']}" if e.get("photo_heure") else ""),
           font=police(13), fill=GRIS)
    cadre = (8, 322, 311, 472)
    chemin = os.path.join(photos, e["photo"]) if e.get("photo") else ""
    if chemin and os.path.exists(chemin):
        try:
            p = Image.open(chemin).convert("RGB")
            p.thumbnail((cadre[2] - cadre[0], cadre[3] - cadre[1]))
            img.paste(p, (cadre[0] + (cadre[2] - cadre[0] - p.width) // 2, cadre[1]))
            return img
        except OSError:
            pass
    d.rounded_rectangle(cadre, 10, fill=CARTE)
    d.text((160, 397), f"GPS {e['gps']}", font=police(14), fill=GRIS, anchor="mm")
    return img


def dessiner_paysage(e, photos, camera=None):
    """Image 480x320 (horizontal) du tableau de bord ; camera = image IA en direct (PIL) ou None."""
    img = Image.new("RGB", (480, 320), FOND)
    d = ImageDraw.Draw(img)
    feu = e["feu"]
    clignote = feu and int(time.time() * 2) % 2

    d.rectangle((0, 0, 479, 38), fill=VERT)
    d.text((10, 7), "FIREWATCH", font=police(21, True), fill="white")
    d.text((470, 10), e["heure"], font=police(17), fill="white", anchor="ra")

    couleur = (150, 20, 20) if clignote else ROUGE if feu else VERT
    titre = "FEU !" if feu else "NORMAL"
    if not feu and e.get("risque") == 2:
        couleur, titre = (232, 115, 12), "DANGER"
    elif not feu and e.get("risque") == 1:
        couleur, titre = (200, 150, 0), "PRÉ-ALERTE"
    d.rounded_rectangle((6, 46, 236, 122), 10, fill=couleur)
    d.text((121, 72), titre, font=police(26, True), fill="white", anchor="mm")
    detail = f"depuis {e['depuis']}" if feu and e.get("depuis") else ((e.get("niveau") or "").split(" : ", 1)[-1][:30] if titre in ("PRÉ-ALERTE", "DANGER") else e["zone"])
    d.text((121, 104), detail, font=police(14), fill="white", anchor="mm")

    tuiles = [temp_tuile(e), gaz_tuile(e), ("Flamme", "OUI" if e["flamme"] else "non", e["flamme"]), ia_tuile(e)]
    for i, (lab, val, alerte) in enumerate(tuiles):
        x, y = 6 + (i % 2) * 118, 130 + (i // 2) * 94
        d.rounded_rectangle((x, y, x + 112, y + 86), 10, fill=(90, 25, 25) if alerte else CARTE)
        d.text((x + 9, y + 9), lab, font=police(13), fill=GRIS)
        d.text((x + 9, y + 36), val, font=police(23, True), fill=(255, 120, 120) if alerte else TEXTE)

    cadre = (244, 68, 474, 264)
    if camera is not None:                     # caméra IA en direct (boîtes rouges = feu, grises = fumée)
        if int(time.time() * 2) % 2:
            d.ellipse((247, 51, 257, 61), fill=(230, 30, 30))
        d.text((262, 48), "Caméra IA en direct", font=police(13), fill=GRIS)
    else:
        d.text((246, 48), "Dernière photo" + (f"  {e['photo_heure']}" if e.get("photo_heure") else ""),
               font=police(13), fill=GRIS)
    chemin = os.path.join(photos, e["photo"]) if e.get("photo") else ""
    photo_ok = False
    if camera is not None:
        p = camera.copy()
        p.thumbnail((cadre[2] - cadre[0], cadre[3] - cadre[1]))
        img.paste(p, (cadre[0] + (cadre[2] - cadre[0] - p.width) // 2,
                      cadre[1] + (cadre[3] - cadre[1] - p.height) // 2))
        photo_ok = True
    elif chemin and os.path.exists(chemin):
        try:
            p = Image.open(chemin).convert("RGB")
            p.thumbnail((cadre[2] - cadre[0], cadre[3] - cadre[1]))
            img.paste(p, (cadre[0] + (cadre[2] - cadre[0] - p.width) // 2,
                          cadre[1] + (cadre[3] - cadre[1] - p.height) // 2))
            photo_ok = True
        except OSError:
            pass
    if not photo_ok:
        d.rounded_rectangle(cadre, 10, fill=CARTE)
        d.text(((cadre[0] + cadre[2]) // 2, (cadre[1] + cadre[3]) // 2), "Aucune photo", font=police(14),
               fill=GRIS, anchor="mm")
    d.text((359, 280), f"GPS {e['gps']}", font=police(13), fill=GRIS, anchor="mm")
    d.text((359, 302), "Dashboard : port 5000", font=police(12), fill=GRIS, anchor="mm")
    return img


class EcranLCD:
    def __init__(self, etat, photos, periode=1.0, horizontal=True, rotation=90, camera=None):
        """horizontal=True : affichage 480x320 ; rotation=90 ou 270 selon le sens de l'écran ;
        camera() -> image IA en direct (PIL) : affichée à la place de la dernière photo (~4 img/s)."""
        self.etat, self.photos, self.camera = etat, photos, camera
        self.periode = 0.05 if camera else periode             # caméra : aussi vite que l'écran le permet
        self.horizontal, self.rotation = horizontal, rotation
        self.fb = trouver_framebuffer()
        if not self.fb:
            print("(Écran LCD 3.5\" absent : pas de framebuffer SPI)")
            return
        print(f"Écran LCD prêt : {self.fb[0]} {self.fb[1]}x{self.fb[2]} {self.fb[3]} bits")
        threading.Thread(target=self._boucle, daemon=True).start()

    def _octets(self, img):
        dev, l, h, bits, stride = self.fb
        if (l > h) != (img.width > img.height):        # écran configuré en paysage : on tourne l'image
            img = img.rotate(self.rotation, expand=True)
        img = img.resize((l, h)) if img.size != (l, h) else img
        if bits == 16:
            import numpy as np
            a = np.asarray(img, dtype=np.uint16)
            v = ((a[:, :, 0] >> 3) << 11) | ((a[:, :, 1] >> 2) << 5) | (a[:, :, 2] >> 3)
            lignes = v.astype("<u2")
        else:
            import numpy as np
            lignes = np.asarray(img.convert("RGBA").tobytes("raw", "BGRA"), dtype=np.uint8).reshape(h, l * 4)
        brut = lignes.tobytes()
        pas = len(brut) // h
        if pas == stride:
            return brut
        return b"".join(brut[i * pas:(i + 1) * pas].ljust(stride, b"\0") for i in range(h))

    def _boucle(self):
        while True:
            try:
                with open(self.fb[0], "wb") as f:
                    if self.horizontal:
                        image = dessiner_paysage(self.etat(), self.photos, self.camera() if self.camera else None)
                    else:
                        image = dessiner(self.etat(), self.photos)
                    f.write(self._octets(image))
            except Exception as e:
                print("Écran LCD :", e)
                time.sleep(10)
            time.sleep(self.periode)


if __name__ == "__main__":                      # test seul : python3 ecran_lcd.py
    demo = {"feu": False, "depuis": None, "heure": time.strftime("%H:%M:%S"), "zone": "Zone",
            "gps": "31.6420, -8.0080", "temperature": 23.4, "humidite": 49.0, "seuil_temp": 45.0,
            "flamme": False, "alertes": 0, "photo": None, "photo_heure": None}
    import sys
    rotation = int(sys.argv[1]) if len(sys.argv) > 1 else 90          # python3 ecran_lcd.py 270 : autre sens
    lcd = EcranLCD(lambda: {**demo, "heure": time.strftime("%H:%M:%S")}, ".", rotation=rotation)
    if lcd.fb:
        time.sleep(10)
    else:
        dessiner_paysage(demo, ".").save("apercu_lcd.png")
        print("Aperçu enregistré : apercu_lcd.png")
