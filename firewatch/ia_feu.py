"""IA de FireWatch : détection de feu et de fumée dans l'image de la caméra.

Modèle YOLOv8n entraîné sur D-Fire (notebook Colab), exporté au format NCNN (dossier modele_feu_ncnn_model/).
Version légère : seulement les bibliothèques ncnn + numpy + Pillow (pas de PyTorch ni d'Ultralytics sur le Pi).
Une détection n'est « confirmée » que si elle apparaît sur 8 images sur 20 (~1 s) (moins de fausses alertes).
Installation :  pip install ncnn   (+ sudo apt install python3-picamera2)
Test seul :     python3 ia_feu.py
"""
import collections
import os
import threading
import time

import numpy as np
from PIL import Image, ImageDraw

ICI = os.path.dirname(os.path.abspath(__file__))
NOMS = {0: "smoke", 1: "fire"}                       # ordre du jeu de données D-Fire
COULEURS = {"fire": (255, 40, 40), "smoke": (200, 200, 200)}


def preparer(image, taille):
    """Redimensionne l'image (RGB) en carré taille x taille avec bandes grises (letterbox)."""
    h, w = image.shape[:2]
    r = min(taille / w, taille / h)
    nw, nh = int(round(w * r)), int(round(h * r))
    carre = Image.new("RGB", (taille, taille), (114, 114, 114))
    dx, dy = (taille - nw) // 2, (taille - nh) // 2
    carre.paste(Image.fromarray(image).resize((nw, nh), Image.BILINEAR), (dx, dy))
    entree = np.ascontiguousarray(np.asarray(carre, dtype=np.float32).transpose(2, 0, 1) / 255.0)
    return entree, r, dx, dy


def nms(boites, scores, seuil=0.45):
    """Supprime les boîtes qui se chevauchent (garde la plus sûre)."""
    ordre, garde = scores.argsort()[::-1], []
    while ordre.size:
        i = ordre[0]
        garde.append(i)
        x1 = np.maximum(boites[i, 0], boites[ordre[1:], 0])
        y1 = np.maximum(boites[i, 1], boites[ordre[1:], 1])
        x2 = np.minimum(boites[i, 2], boites[ordre[1:], 2])
        y2 = np.minimum(boites[i, 3], boites[ordre[1:], 3])
        inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
        aire = (boites[:, 2] - boites[:, 0]) * (boites[:, 3] - boites[:, 1])
        iou = inter / (aire[i] + aire[ordre[1:]] - inter + 1e-6)
        ordre = ordre[1:][iou < seuil]
    return garde


class ModeleFeu:
    """Le réseau YOLOv8n au format NCNN : image RGB -> liste de (classe, score, x1, y1, x2, y2)."""

    def __init__(self, dossier, taille=416):
        import ncnn
        self.ncnn, self.taille = ncnn, taille
        self.net = ncnn.Net()
        self.net.opt.num_threads = 4
        self.net.load_param(os.path.join(dossier, "model.ncnn.param"))
        self.net.load_model(os.path.join(dossier, "model.ncnn.bin"))

    def detecter(self, image, conf=0.25):
        entree, r, dx, dy = preparer(image, self.taille)
        ex = self.net.create_extractor()
        ex.input("in0", self.ncnn.Mat(entree).clone())
        _, sortie = ex.extract("out0")
        sortie = np.array(sortie)                      # (6, N) : cx, cy, w, h, score fumée, score feu
        scores = sortie[4:].T
        classes, meilleurs = scores.argmax(1), scores.max(1)
        ok = meilleurs >= conf
        if not ok.any():
            return []
        cx, cy, w, h = sortie[:4, ok]
        boites = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], 1)
        boites = (boites - [dx, dy, dx, dy]) / r      # retour aux coordonnées de la photo
        resultat = []
        for c in np.unique(classes[ok]):
            sel = np.where(classes[ok] == c)[0]
            for i in nms(boites[sel], meilleurs[ok][sel]):
                j = sel[i]
                resultat.append((NOMS[int(c)], float(meilleurs[ok][j]), *boites[j].tolist()))
        return resultat


def annoter(image, detections):
    """Dessine les boîtes feu (rouge) / fumée (gris) sur l'image."""
    img = Image.fromarray(image)
    d = ImageDraw.Draw(img)
    for nom, score, x1, y1, x2, y2 in detections:
        c = COULEURS[nom]
        d.rectangle((x1, y1, x2, y2), outline=c, width=4)
        etiquette = f"{'feu' if nom == 'fire' else 'fumée'} {score:.0%}"
        d.rectangle((x1, max(0, y1 - 22), x1 + 9 * len(etiquette), y1), fill=c)
        d.text((x1 + 3, max(0, y1 - 20)), etiquette, fill="black")
    return img


class DetecteurIA:
    def __init__(self, dossier_modele=os.path.join(ICI, "modele_feu_ncnn_model"), seuil=0.45,
                 confirmations=8, fenetre=20, taille=416):     # ~20 img/s : 8 images sur 20 = 1 s
        self.actif = False
        self.seuil, self.confirmations = seuil, confirmations
        self.scores = {"fire": 0.0, "smoke": 0.0}
        self.historique = {"fire": collections.deque(maxlen=fenetre), "smoke": collections.deque(maxlen=fenetre)}
        self.image, self.detections = None, []
        self.preuve = None            # (heure, score, image, détections) : meilleure image où l'IA a vu feu / fumée
        self.fps = 0.0
        self.verrou = threading.Lock()
        self.numero = 0                   # numéro de la dernière image caméra (vidéo du tableau de bord)
        self.cache_jpeg = (-1, None)      # (numéro, JPEG) : chaque image n'est encodée qu'une fois
        self.verrou_jpeg = threading.Lock()
        if not os.path.isdir(dossier_modele):
            print("(IA désactivée : dossier", os.path.basename(dossier_modele), "absent)")
            return
        try:
            self.modele = ModeleFeu(dossier_modele, taille)
        except Exception as e:
            print("(IA désactivée : modèle :", e, ") -> pip install ncnn")
            return
        try:
            from picamera2 import Picamera2
            self.camera = Picamera2()
            self.camera.configure(self.camera.create_video_configuration(
                main={"size": (1280, 720), "format": "RGB888"}))
            self.camera.start()
            time.sleep(1)
        except Exception as e:
            print("(IA désactivée : caméra :", e, ") -> sudo apt install python3-picamera2")
            return
        self.actif = True
        threading.Thread(target=self._boucle, daemon=True).start()
        print(f"IA prête : YOLOv8n NCNN {taille}px, seuil {seuil:.0%}")

    def _boucle(self):
        while True:
            debut = time.time()
            try:
                image = self.camera.capture_array()[:, :, :3][:, :, ::-1].copy()   # BGR -> RGB
                detections = self.modele.detecter(image)
                meilleurs = {"fire": 0.0, "smoke": 0.0}
                for nom, score, *_ in detections:
                    meilleurs[nom] = max(meilleurs[nom], score)
                with self.verrou:
                    self.scores, self.image, self.detections = meilleurs, image, detections
                    self.numero += 1
                    score = max(meilleurs["fire"] * 2, meilleurs["smoke"])      # le feu compte plus que la fumée
                    p = self.preuve
                    if score >= self.seuil and (p is None or time.time() - p[0] > 10 or score >= p[1]):
                        self.preuve = (time.time(), score, image, detections)   # garde l'image la plus nette du feu
                    for nom, s in meilleurs.items():
                        self.historique[nom].append(s >= self.seuil)
                self.fps = 0.8 * self.fps + 0.2 / max(time.time() - debut, 1e-3)
            except Exception as e:
                print("IA :", e)
                time.sleep(2)

    def _confirme(self, nom):
        return self.actif and sum(self.historique[nom]) >= self.confirmations

    @property
    def feu(self):
        return self._confirme("fire")

    @property
    def fumee(self):
        return self._confirme("smoke")

    def etat(self):
        return {"actif": self.actif, "feu": round(self.scores["fire"] * 100), "fumee": round(self.scores["smoke"] * 100),
                "feu_ok": self.feu, "fumee_ok": self.fumee, "fps": round(self.fps, 1)}

    def resume(self):
        """Texte court pour les messages Telegram."""
        if not self.actif:
            return ""
        return f"IA caméra : feu {self.scores['fire']:.0%}, fumée {self.scores['smoke']:.0%}"

    def image_annotee(self, largeur=640):
        """Dernière image de la caméra avec les boîtes feu / fumée (PIL), ou None."""
        with self.verrou:
            if self.image is None:
                return None
            image, detections = self.image, list(self.detections)
        r = min(1.0, largeur / image.shape[1])               # réduire d'abord : beaucoup plus rapide
        petite = np.asarray(Image.fromarray(image).resize((round(image.shape[1] * r), round(image.shape[0] * r))))
        return annoter(petite, [(n, s, *(v * r for v in b)) for n, s, *b in detections])

    def jpeg(self, largeur=640, qualite=70):
        """Dernière image annotée en JPEG, pour la vidéo en direct du tableau de bord."""
        import io
        img = self.image_annotee(largeur)
        if img is None:
            return None
        tampon = io.BytesIO()
        img.save(tampon, "JPEG", quality=qualite)
        return tampon.getvalue()

    def jpeg_suivant(self, apres=-1, attente=1.0, largeur=512):
        """(numéro, JPEG) de la première image plus récente que `apres` (attend jusqu'à `attente` s).
        Une seule compression par image, même avec plusieurs navigateurs ouverts."""
        fin = time.time() + attente
        while self.numero <= apres and time.time() < fin:
            time.sleep(0.01)
        with self.verrou_jpeg:
            n = self.numero
            if self.cache_jpeg[0] != n:
                self.cache_jpeg = (n, self.jpeg(largeur, 65))   # plus léger = plus fluide en WiFi
            return self.cache_jpeg

    def sauver_photo(self, chemin):
        """Enregistre l'image où l'IA a le mieux vu le feu / la fumée (10 dernières secondes),
        sinon la dernière image de la caméra, avec les boîtes feu / fumée."""
        with self.verrou:
            if self.preuve and time.time() - self.preuve[0] < 10:
                _, _, image, detections = self.preuve
            elif self.image is not None:
                image, detections = self.image, self.detections
            else:
                return False
            image, detections = image.copy(), list(detections)
        annoter(image, detections).save(chemin, quality=90)
        return True


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:                          # python3 ia_feu.py photo.jpg : test sur une image
        m = ModeleFeu(os.path.join(ICI, "modele_feu_ncnn_model"))
        img = np.asarray(Image.open(sys.argv[1]).convert("RGB"))
        det = m.detecter(img)
        for nom, score, *b in det:
            print(f"{nom:5s} {score:.0%}  boîte {[round(v) for v in b]}")
        annoter(img, det).save("test_ia.jpg")
        print(len(det), "détection(s) -> test_ia.jpg")
        raise SystemExit
    ia = DetecteurIA()
    if not ia.actif:
        raise SystemExit("IA non démarrée (voir le message ci-dessus)")
    try:
        while True:
            time.sleep(1)
            e = ia.etat()
            print(f"feu {e['feu']:3d} %  fumée {e['fumee']:3d} %  {'FEU CONFIRMÉ ' if e['feu_ok'] else ''}"
                  f"{'FUMÉE CONFIRMÉE ' if e['fumee_ok'] else ''} ({e['fps']} img/s)")
    except KeyboardInterrupt:
        ia.sauver_photo("test_ia.jpg")
        print("Dernière image annotée : test_ia.jpg")
