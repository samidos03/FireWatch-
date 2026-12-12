"""FireWatch v2 : une zone, capteur de flamme IR, LED verte/rouge, alerte Telegram.

Câblage (Pi posé ports USB en haut) :
  capteur de flamme : VCC -> broche 1, GND -> broche 9, D0 -> broche 11 (GPIO17)
  LED verte  : broche 32 (GPIO12) -> résistance 330 ohms -> LED -> ligne bleue
  LED rouge  : broche 36 (GPIO16) -> résistance 330 ohms -> LED -> ligne bleue
  masse      : broche 34 (GND) -> ligne bleue
  buzzer     : + -> broche 38 (GPIO20), - -> ligne bleue
  3,3 V      : broche 17 -> ligne rouge (alimente l'OLED et le DHT22)
  OLED I2C   : VCC -> ligne rouge, GND -> ligne bleue, SDA -> broche 3, SCL -> broche 5
  DHT22      : + -> ligne rouge, - -> ligne bleue, DATA -> broche 16 (GPIO23, dtoverlay=dht11,gpiopin=23)
Gaz MQ-2 : via l'Arduino Uno en USB (AO -> A1, croquis firewatch_capteurs.ino)
Tableau de bord : http://<IP du Pi>:5000
Écran LCD 3.5" (F) : MOSI 19, SCLK 23, CS 24, DC 15, RST 13, BL 12, VCC 4, GND 6 (dtoverlay=mipi-dbi-spi)
Clé Telegram : fichier .env à côté de ce programme (TELEGRAM_TOKEN=..., TELEGRAM_CHAT=...).
Appel Telegram voix IA (optionnel) : appel_telegram.py + TG_API_ID / TG_API_HASH / TG_CALL_USER dans .env.
Appel de secours : CALLMEBOT_USER=@pseudo dans .env, après /start à @CallMeBot_txtbot.
Caméra ESP32-CAM (optionnelle) : ajouter ESP32_CAM=http://<IP de l'ESP32> dans .env.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from collections import deque

from gpiozero import LED, Buzzer, DigitalInputDevice

import dashboard
from capteurs import DHT22, Ecran
from ecran_lcd import EcranLCD
from ia_feu import DetecteurIA
from gaz import CapteurGaz

ETAT = {"feu": False, "depuis": None, "niveau": "", "risque": 0, "ia": {"actif": False}, "alertes": 0, "photo": None, "photo_heure": None,
        "demarrage": time.strftime("%d/%m %H:%M")}
JOURNAL = deque(maxlen=60)
_print = print


def print(*args, **kwargs):                 # chaque message du terminal va aussi dans le journal du tableau de bord
    _print(*args, **kwargs)
    texte = re.sub(r"^\d\d:\d\d:\d\d ", "", " ".join(str(a) for a in args))   # l'heure est déjà dans le journal
    JOURNAL.appendleft((time.strftime("%H:%M:%S"), texte))


ZONE, GPS = "Zone", "31.6420, -8.0080"
capteur = DigitalInputDevice(17, pull_up=None, active_state=True)    # D0 à 1 = flamme (module de la maquette)
verte, rouge = LED(12), LED(16)
buzzer = Buzzer(20)                                                # broche 38
SEUIL_TEMP = 45.0                                                   # °C : température anormale (affichage)

env = {}
fichier_env = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(fichier_env):
    for ligne in open(fichier_env, encoding="utf-8"):
        if "=" in ligne:
            k, v = ligne.strip().split("=", 1)
            env[k] = v
TOKEN, CHAT = env.get("TELEGRAM_TOKEN", ""), env.get("TELEGRAM_CHAT", "")
CALLMEBOT_USER = env.get("CALLMEBOT_USER", "")   # ex. @mon_pseudo (appel Telegram via CallMeBot)
ESP32_CAM = env.get("ESP32_CAM", "")          # ex. http://192.168.1.50 (vide = caméra du Pi)


def telegram(texte):
    if not TOKEN or not CHAT:
        print("(Telegram non configuré)")
        return
    data = urllib.parse.urlencode({"chat_id": CHAT, "text": texte}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data, timeout=10)
        print("Telegram envoyé")
    except Exception as e:
        print("Échec Telegram :", e)


PHOTOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "photos")


VERROU_CAMERA = threading.Lock()                 # une seule photo à la fois (la caméra ne se partage pas)


def prendre_photo(prefixe="feu"):
    """Prend une photo (ESP32-CAM ou caméra du Pi) ; renvoie son chemin, ou "" en cas d'échec."""
    with VERROU_CAMERA:
        return _prendre_photo(prefixe)


def _prendre_photo(prefixe):
    if ia.actif:                                        # la caméra est ouverte par l'IA : image annotée
        os.makedirs(PHOTOS, exist_ok=True)
        chemin = os.path.join(PHOTOS, time.strftime(f"{prefixe}_%Y%m%d_%H%M%S.jpg"))
        if ia.sauver_photo(chemin):
            print("Photo (IA) :", os.path.basename(chemin))
            ETAT["photo"], ETAT["photo_heure"] = os.path.basename(chemin), time.strftime("%H:%M:%S")
            return chemin
        print("Échec photo IA")
        return ""
    os.makedirs(PHOTOS, exist_ok=True)
    chemin = os.path.join(PHOTOS, time.strftime(f"{prefixe}_%Y%m%d_%H%M%S.jpg"))
    try:
        if ESP32_CAM:                                   # photo prise par l'ESP32-CAM en Wi-Fi
            with urllib.request.urlopen(ESP32_CAM.rstrip("/") + "/capture", timeout=10) as r, \
                    open(chemin, "wb") as f:
                f.write(r.read())
        else:                                           # caméra branchée sur le Pi
            subprocess.run(["rpicam-still", "-n", "-t", "1500", "--width", "1280", "--height", "720",
                            "-o", chemin], check=True, capture_output=True, timeout=20)
        print("Photo :", os.path.basename(chemin))
        ETAT["photo"], ETAT["photo_heure"] = os.path.basename(chemin), time.strftime("%H:%M:%S")
        return chemin
    except Exception as e:
        print("Échec photo :", e)
        return ""


def photo_telegram(legende):
    """Prend une photo et l'envoie sur Telegram."""
    chemin = prendre_photo()
    if not chemin or not TOKEN or not CHAT:
        return
    try:
        subprocess.run(["curl", "-s", "-F", f"chat_id={CHAT}", "-F", f"caption={legende}",
                        "-F", f"photo=@{chemin}", f"https://api.telegram.org/bot{TOKEN}/sendPhoto"],
                       check=True, capture_output=True, timeout=30)
        print("Photo envoyée sur Telegram")
    except Exception as e:
        print("Échec envoi photo :", e)


ICI = os.path.dirname(os.path.abspath(__file__))
MESSAGE_VOIX = ("Alerte incendie. Un feu a été détecté dans la zone. "
                "Les secours sont prévenus. Veuillez évacuer la zone.")


VOIX_HUMAINE = env.get("VOIX", "fr-FR-DeniseNeural")    # ou fr-FR-HenriNeural (voix d'homme)


def coord_parlee(valeur, positif, negatif):
    """'-8.0080' -> '8 virgule 0, 0, 8, 0 ouest' : décimales lues chiffre par chiffre."""
    v = valeur.strip()
    sens = negatif if v.startswith("-") else positif
    entier, _, decimales = v.lstrip("+-").partition(".")
    return f"{int(entier)} virgule {', '.join(decimales)} {sens}" if decimales else f"{int(entier)} {sens}"


def texte_appel(h):
    """Texte lu par la voix de l'appel CallMeBot : zone, heure, coordonnées exactes (répété 3 fois)."""
    zone = ZONE.replace(" - ", " ")
    lat, lon = [c.strip() for c in GPS.split(",")]
    return (f"Alerte incendie dans la {zone}, à {int(h[:2])} heures {int(h[3:5])}. "
            f"Latitude {coord_parlee(lat, 'nord', 'sud')}. Longitude {coord_parlee(lon, 'est', 'ouest')}. "
            f"Veuillez intervenir.")


def texte_annonce(h):
    """Annonce vocale de l'alerte : zone, heure et coordonnées GPS exactes, répétées."""
    zone = ZONE.replace(" - ", " ")
    lat, lon = [c.strip() for c in GPS.split(",")]
    heures, minutes = int(h[:2]), int(h[3:5])
    position = (f"latitude {coord_parlee(lat, 'nord', 'sud')}, "
                f"longitude {coord_parlee(lon, 'est', 'ouest')}")
    return (f"Alerte incendie ! Alerte incendie ! Un feu a été détecté dans la {zone}, "
            f"à {heures} heures {minutes}. Coordonnées GPS : {position}. "
            f"Je répète : {zone}, {position}. "
            f"Les secours sont prévenus. Veuillez évacuer la zone.")


def trouver_voix():
    """Cherche le modèle Piper français (.onnx) dans les dossiers habituels du projet."""
    for motif in (os.path.join(ICI, "voices", "*.onnx"), os.path.expanduser("~/firewatch/voices/*.onnx"),
                  os.path.expanduser("~/firewatch/**/fr_FR*.onnx")):
        trouves = sorted(glob.glob(motif, recursive=True))
        if trouves:
            return trouves[0]
    return ""


def preparer_voix(texte=MESSAGE_VOIX, silencieux=False):
    """Génère le fichier audio de l'annonce (voix IA Piper, hors ligne) : alerte.wav."""
    wav = os.path.join(ICI, "alerte.wav")
    modele = trouver_voix()
    piper = shutil.which("piper") or os.path.expanduser("~/firewatch/venv/bin/piper")
    edge = shutil.which("edge-tts") or os.path.expanduser("~/firewatch/venv/bin/edge-tts")
    if os.path.exists(edge) and shutil.which("ffmpeg"):   # voix neuronale très naturelle (Internet)
        mp3 = os.path.join(ICI, "alerte.mp3")
        try:
            subprocess.run([edge, "--voice", VOIX_HUMAINE, "--rate=-5%", "--text", texte, "--write-media", mp3],
                           check=True, capture_output=True, timeout=40)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp3, "-ar", "48000", "-ac", "1", wav],
                           check=True, timeout=40)
            if not silencieux:
                print("Voix humaine prête (Edge TTS :", VOIX_HUMAINE + ")")
            return wav
        except Exception as e:
            print("Voix Edge TTS indisponible, voix Piper utilisée :", str(e)[:80])
    try:
        if modele and os.path.exists(piper):
            subprocess.run([piper, "-m", modele, "-f", wav], input=texte.encode(),
                           check=True, capture_output=True, timeout=120)
            if not silencieux:
                print("Voix IA prête (Piper :", os.path.basename(modele) + ")")
        elif shutil.which("espeak-ng"):
            subprocess.run(["espeak-ng", "-v", "fr", "-s", "140", "-w", wav, texte], check=True)
            print("Voix de secours prête (espeak-ng)")
        else:
            print("(Aucune voix : installer Piper ou espeak-ng)")
            return ""
        return wav
    except Exception as e:
        print("Échec préparation voix :", e)
        return ""


def preparer_ogg(wav):
    """Convertit l'annonce en OGG/Opus : format des messages vocaux Telegram."""
    if not wav or not shutil.which("ffmpeg"):
        return ""
    ogg = wav[:-4] + ".ogg"
    try:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libopus", "-b:a", "32k", ogg],
                       check=True, timeout=60)
        return ogg
    except Exception:
        return ""


def vocal_telegram(wav=None, ogg=None):
    """Envoie l'annonce de la voix IA comme message vocal (ou fichier audio si ffmpeg absent)."""
    wav, ogg = (wav, ogg) if wav else (WAV_ALERTE, OGG_ALERTE)
    if not TOKEN or not CHAT or not wav:
        return
    if ogg:
        methode, champ, fichier = "sendVoice", "voice", ogg
    else:
        methode, champ, fichier = "sendDocument", "document", wav
    try:
        subprocess.run(["curl", "-s", "-F", f"chat_id={CHAT}", "-F", f"{champ}=@{fichier}",
                        f"https://api.telegram.org/bot{TOKEN}/{methode}"],
                       check=True, capture_output=True, timeout=30)
        print("Message vocal envoyé sur Telegram")
    except Exception as e:
        print("Échec message vocal :", e)


dernier_appel = 0.0


def appel_callmebot(texte_voix=MESSAGE_VOIX, essais=3, pause=45):
    """Fait sonner le téléphone par un appel Telegram (CallMeBot) qui lit l'alerte à voix haute.
    Le service gratuit refuse parfois l'appel (FLOOD, ligne occupée) : on réessaie."""
    global dernier_appel
    if not CALLMEBOT_USER:
        return
    if time.time() - dernier_appel < 70:                # CallMeBot : 1 appel par minute maximum
        print("Appel CallMeBot ignoré : un appel a déjà été passé il y a moins de 70 s")
        return
    dernier_appel = time.time()
    params = urllib.parse.urlencode({"user": CALLMEBOT_USER, "text": texte_voix,
                                     "lang": "fr-FR-Standard-A", "rpt": "3"})
    for essai in range(1, essais + 1):
        try:
            with urllib.request.urlopen("https://api.callmebot.com/start.php?" + params, timeout=90) as r:
                reponse = r.read().decode(errors="ignore")
        except Exception as e:
            reponse = f"Error: {e}"
        texte = re.sub(r"(?is)<(script|style).*?</\1>", " ", reponse)      # la réponse est une page HTML
        texte = re.sub(r"<[^>]+>", "\n", texte)
        lignes = [l.strip() for l in texte.splitlines() if l.strip()]
        erreurs = [l for l in lignes if l.lower().startswith("error") or "FLOOD" in l]
        if not erreurs:
            print(f"Appel CallMeBot lancé (essai {essai}) :", lignes[-2] if len(lignes) > 1 else "OK")
            return
        motif = "FLOOD (serveur saturé)" if "FLOOD" in erreurs[0] else erreurs[0][:90]
        print(f"Appel CallMeBot refusé (essai {essai}/{essais}) : {motif}")
        if essai < essais:
            time.sleep(pause)
    print("Appel CallMeBot abandonné : l'alerte Telegram, la photo et le vocal sont déjà envoyés")


APPEL = env.get("APPEL", "telegram")    # "telegram" : 2e compte seul ; "callmebot" ; "les_deux"


def appel_voix_ia(texte_voix=MESSAGE_VOIX, heure=None):
    """Appels de l'alerte : 1) le 2e compte FireWatch appelle avec une sirène (appel_telegram.py),
    2) CallMeBot appelle et sa voix lit la zone, l'heure et les coordonnées GPS."""
    texte = texte_appel(heure) if heure else texte_voix
    if APPEL in ("telegram", "les_deux"):
        script = os.path.join(ICI, "appel_telegram.py")
        session = os.path.join(ICI, "firewatch_appel.session")
        if os.path.exists(script) and os.path.exists(session) and env.get("TG_API_ID"):
            try:
                r = subprocess.run([sys.executable, script], cwd=ICI, capture_output=True, text=True, timeout=150)
                if r.returncode == 0:
                    print("Appel Telegram (sirène d'alerte) passé")
                else:
                    print("Échec appel Telegram :", (r.stderr or r.stdout or "?").strip().splitlines()[-1][:120])
            except Exception as e:
                print("Échec appel Telegram :", e)
    if APPEL in ("callmebot", "les_deux"):            # APPEL=telegram : jamais CallMeBot
        appel_callmebot(texte)


def parler():
    """Joue l'annonce vocale 2 fois (haut-parleur, HDMI ou écouteurs Bluetooth)."""
    if not WAV_ALERTE:
        return
    lecteur = ["pw-play", WAV_ALERTE] if shutil.which("pw-play") else ["aplay", "-q", WAV_ALERTE]
    for _ in range(2):
        subprocess.run(lecteur, check=False, timeout=60)


WAV_ALERTE = preparer_voix()
OGG_ALERTE = preparer_ogg(WAV_ALERTE)


def alerte(texte, heure_feu=None, photo=False, voix=None):
    """Envoi en arrière-plan : la surveillance continue pendant l'envoi.
    heure_feu donnée = alerte feu : annonce vocale (zone, heure, GPS), photo, vocal Telegram, appel."""
    def envoyer():
        global WAV_ALERTE, OGG_ALERTE
        telegram(texte)
        if photo and not heure_feu:                       # danger : photo (annotée par l'IA si elle tourne)
            photo_telegram(f"📷 {ZONE} - {time.strftime('%H:%M:%S')}")
        if voix and not heure_feu:                        # pré-alerte / danger : message vocal, sans appel
            wav = preparer_voix(voix, silencieux=True)
            if wav:
                vocal_telegram(wav, preparer_ogg(wav))
        if heure_feu:
            annonce = texte_annonce(heure_feu)
            wav = preparer_voix(annonce, silencieux=True)   # même audio : haut-parleur, vocal et appel
            if wav:
                WAV_ALERTE, OGG_ALERTE = wav, preparer_ogg(wav)
            threading.Thread(target=parler, daemon=True).start()
            photo_telegram(f"📷 {ZONE} - {heure_feu}")
            vocal_telegram()
            appel_voix_ia(annonce, heure_feu)
    threading.Thread(target=envoyer, daemon=True).start()


def etat_tableau():
    """Données envoyées au tableau de bord chaque seconde."""
    ETAT["ia"] = ia.etat()
    ETAT["gaz"] = gaz.etat()
    return {**ETAT, "flamme": capteur.is_active, "zone": ZONE, "gps": GPS, "heure": time.strftime("%H:%M:%S"),
            "temperature": dht.temperature if dht.valide else None,
            "humidite": dht.humidite if dht.valide else None, "dht_ok": dht.valide,
            "oled_ok": ecran.oled is not None, "seuil_temp": SEUIL_TEMP, "journal": list(JOURNAL)[:40],
            "config": {"telegram": "OK" if TOKEN and CHAT else "",
                       "voix": "Edge TTS / Piper" if WAV_ALERTE else "",
                       "appel": APPEL if (CALLMEBOT_USER or env.get("TG_API_ID")) else "",
                       "gaz": "MQ-2 (Arduino)" if gaz.valide else "",
                       "ia": f"YOLOv8n ({ia.fps:.1f} img/s)" if ia.actif else "",
                       "camera": "ESP32-CAM" if ESP32_CAM else ("Pi Camera" if shutil.which("rpicam-still") else "")}}


def couper_buzzer():
    buzzer.off()
    print("Buzzer coupé depuis le tableau de bord")


dht, ecran = DHT22(), Ecran()
ia = DetecteurIA(seuil=float(env.get("IA_SEUIL", "0.45")))
gaz = CapteurGaz(seuil=int(env.get("GAZ_PREALERTE", "80")),
                 chauffe=int(env.get("GAZ_CHAUFFE", "60")))      # préchauffage du MQ-2 (s)


# 4 situations : NORMAL (rien) ; 1 = PRÉ-ALERTE (gaz détecté) ; 2 = DANGER (beaucoup de gaz, humidité très
# haute, température très haute ou fumée vue par l'IA) ; FEU (flamme) = alerte complète + APPEL (le seul cas d'appel)
SEUILS = {
    "gaz": (int(env.get("GAZ_PREALERTE", "80")), int(env.get("GAZ_DANGER", "200"))),   # hausse par rapport à l'air normal
    "hum": float(env.get("HUM_DANGER", "80")),
    "temp": float(env.get("TEMP_DANGER", "45")),
}
NOMS_NIVEAU = {0: "", 1: "PRÉ-ALERTE", 2: "DANGER"}


def evaluer_risque(ia_fumee):
    """Renvoie (niveau 0/1/2, raisons) d'après le gaz, l'humidité, la température et la fumée vue par l'IA."""
    danger, pre = [], []
    if gaz.valide and not gaz.en_chauffe:
        p, d = SEUILS["gaz"]
        if gaz.hausse >= d:
            danger.append(f"beaucoup de gaz (+{gaz.hausse})")
        elif gaz.hausse >= p:
            pre.append(f"gaz détecté (+{gaz.hausse})")
    if dht.valide:
        if dht.humidite >= SEUILS["hum"]:
            danger.append(f"humidité très haute ({dht.humidite:.0f} %)")
        if dht.temperature >= SEUILS["temp"]:
            danger.append(f"température très haute ({dht.temperature} °C)")
    if ia_fumee:
        danger.append("fumée vue par l'IA caméra")
    if danger:
        return 2, danger + pre
    if pre:
        return 1, pre
    return 0, []


def parle(raisons):
    """Raisons lisibles à voix haute (sans les chiffres entre parenthèses)."""
    return ", ".join(re.sub(r"\s*\(.*?\)", "", r) for r in raisons)


def mesures_texte():
    lignes = []
    if dht.valide:
        lignes.append(f"Température : {dht.temperature} °C - Humidité : {dht.humidite:.0f} %")
    if gaz.valide:
        lignes.append(f"Gaz MQ-2 : {gaz.valeur} (normal {round(gaz.base)}, hausse +{gaz.hausse} ; "
                      f"pré-alerte +{SEUILS['gaz'][0]}, danger +{SEUILS['gaz'][1]})")
    if ia.actif:
        lignes.append(ia.resume())
    return "\n".join(lignes)


def niveau_alerte(ir, ia_feu, ia_fumee):
    """Fusion capteur IR + IA caméra : renvoie le texte du niveau d'alerte."""
    if ir and (ia_feu or ia_fumee):
        return "CONFIRMÉ (capteur IR + IA caméra)"
    if ia_feu:
        return "IA caméra : feu détecté"
    if ir:
        return "Capteur IR seul" + (" (l'IA ne voit pas de feu : à vérifier)" if ia.actif else "")
    return ""


dashboard.demarrer(etat_tableau, PHOTOS, {"photo": lambda: prendre_photo("manuel"), "silence": couper_buzzer},
                    video=ia.jpeg_suivant if ia.actif else None)      # vidéo IA en direct
EcranLCD(etat_tableau, PHOTOS, rotation=int(env.get("LCD_ROTATION", "90")),
         camera=(lambda: ia.image_annotee(240)) if ia.actif else None)   # caméra IA en direct sur l'écran                      # écran 3.5" Waveshare (si branché)
feu, vus, dernier_vu = False, 0, 0.0
prochain_ecran = 0.0
risque, risque_candidat, depuis_candidat, dernier_risque = 0, 0, 0.0, 0.0
lectures = deque(maxlen=10)                     # 10 dernières lectures du capteur IR (2 s)
verte.on()
print("FireWatch démarré - surveillance de", ZONE)
try:
    while True:
        lectures.append(capteur.is_active)
        ir, ia_feu, ia_fumee = sum(lectures) >= 3, ia.feu, ia.fumee   # IR : 3 détections sur 2 s (flamme qui vacille) ; IA : 3 images sur 5
        if ir or ia_feu or (feu and ia_fumee):
            dernier_vu = time.time()
        if feu:
            ETAT["niveau"] = niveau_alerte(ir, ia_feu, ia_fumee) or ETAT["niveau"]
        # niveaux 1 (RISQUE) et 2 (DANGER) : un message Telegram quand le niveau monte, un autre au retour au calme
        niveau, raisons = evaluer_risque(ia_fumee)
        if niveau != risque_candidat:
            risque_candidat, depuis_candidat = niveau, time.time()
        if niveau > 0:
            dernier_risque = time.time()
        stable = time.time() - depuis_candidat >= 3            # le niveau doit tenir 3 s (pas de fausse alerte)
        if stable and niveau > risque:                          # le risque monte
            risque = niveau
            h = time.strftime("%H:%M:%S")
            print(h, NOMS_NIVEAU[niveau], ":", ", ".join(raisons))
            zone_parlee = ZONE.replace("-", "")
            if niveau == 1:
                texte = (f"🟡 PRÉ-ALERTE - {ZONE}\n{', '.join(raisons)}\n"
                         f"Heure : {h}\nGPS : {GPS}\n{mesures_texte()}\nSurveillance renforcée.")
                voix = f"Pré-alerte incendie dans la {zone_parlee}. {parle(raisons)}. Surveillance renforcée."
            else:
                texte = (f"🟠 DANGER D'INCENDIE - {ZONE}\n{', '.join(raisons)}\n"
                         f"Heure : {h}\nGPS : {GPS}\n{mesures_texte()}\nAucune flamme vue pour l'instant : vérifiez la zone !")
                voix = (f"Attention, danger d'incendie dans la {zone_parlee}. {parle(raisons)}. "
                        "Vérifiez la zone immédiatement.")
            alerte(texte, photo=(niveau == 2), voix=voix)
        elif risque and niveau == 0 and time.time() - dernier_risque > 30:
            risque = 0                                          # 30 s sans aucun signe : retour au calme
            print(time.strftime("%H:%M:%S"), "Risque terminé")
            if not feu:
                alerte(f"✅ {ZONE} : situation normale (gaz, humidité et température revenus à la normale)")
        elif risque == 2 and stable and niveau == 1:
            risque = 1                                          # danger -> risque, sans message
        if not feu:
            ETAT["niveau"] = (f"{NOMS_NIVEAU[risque].capitalize()} : {', '.join(raisons)}"
                              if risque and raisons else NOMS_NIVEAU[risque].capitalize())
        ETAT["risque"] = risque
        if not feu and (ir or ia_feu):
            feu = True
            rouge.blink(0.2, 0.2)                      # la verte reste allumée (système en marche)
            buzzer.beep(0.2, 0.2)                      # le buzzer sonne au rythme de la LED rouge
            h = time.strftime("%H:%M:%S")
            print(h, "FEU DÉTECTÉ")
            ETAT["depuis"], ETAT["alertes"] = h, ETAT["alertes"] + 1
            ETAT["niveau"] = niveau_alerte(ir, ia_feu, ia_fumee)
            capteur_ir = "flamme détectée" if ir else "rien"
            alerte(f"🔴 FEU DÉTECTÉ - {ZONE}\nNiveau : {ETAT['niveau']}\nHeure : {h}\nGPS : {GPS}\n"
                   f"Capteur IR : {capteur_ir}\n{mesures_texte()}", heure_feu=h)
        elif feu and time.time() - dernier_vu > 10:    # plus de flamme depuis 10 s
            feu = False
            rouge.off()
            buzzer.off()
            verte.on()
            ETAT["depuis"], ETAT["niveau"] = None, ""
            print(time.strftime("%H:%M:%S"), "Retour à la normale")
            alerte(f"✅ {ZONE} : plus de flamme détectée, retour à la normale")
        ETAT["feu"] = feu
        if time.time() >= prochain_ecran:                 # écran OLED rafraîchi chaque seconde
            prochain_ecran = time.time() + 1
            ecran.afficher(feu, dht.temperature if dht.valide else None, dht.humidite if dht.valide else None,
                           risque=NOMS_NIVEAU[risque])
        time.sleep(0.2)
except KeyboardInterrupt:
    ecran.eteindre()
    verte.off()
    rouge.off()
    buzzer.off()
    print("Arrêt")
