# FireWatch

Détection d'incendie de forêt sur Raspberry Pi 5 (PFM, Master IA M1, FSSM, 2026/2027).

**Version actuelle : `firewatch-v2/`.** Une station fixe surveille une zone : capteur de flamme IR, gaz MQ-2, DHT22 et caméra avec IA (YOLOv8n). Elle signale localement (LED, buzzer, écrans OLED et LCD) et alerte sur Telegram (texte, photo, message vocal, appel).

## Les 4 situations

| Situation | Déclencheur | Réaction |
|---|---|---|
| Normal | rien | LED verte |
| Pré-alerte | hausse de gaz ≥ +80 par rapport à l'air normal appris | message Telegram + message vocal |
| Danger | gaz ≥ +200, humidité ≥ 80 %, température ≥ 45 °C ou fumée vue par l'IA | message + photo + message vocal |
| Feu | flamme vue par le capteur IR ou par l'IA (confirmé si les deux) | tout + buzzer, LED rouge et appel Telegram |

La photo envoyée est l'image où l'IA a le mieux vu le feu dans les 10 dernières secondes.

## Câblage (numéros de broche physiques)

| Composant | Broches |
|---|---|
| Capteur de flamme IR | D0 → 11 (GPIO17), VCC → 1, GND → 9 |
| LED verte / rouge | 32 (GPIO12) / 36 (GPIO16), résistance 330 Ω vers GND |
| Buzzer | + → 38 (GPIO20), − → GND (34) |
| DHT22 | DATA → 16 (GPIO23), `dtoverlay=dht11,gpiopin=23` |
| OLED SSD1306 (I2C 0x3c) | SDA → 3, SCL → 5, 3,3 V → 17 |
| LCD 3,5" ST7796S (SPI) | MOSI 19, MISO 21, SCLK 23, CS 24, DC 15, RST 13, BL 12, VCC 4, GND 6 (`dtoverlay=mipi-dbi-spi`) |
| Caméra IMX708 | connecteur CSI (câble 15 → 22 broches) |
| MQ-2 | AO → A1 de l'Arduino Uno, relié en USB (`/dev/ttyACM0`, croquis `firewatch_capteurs.ino`) |

Le schéma complet et les tests unitaires sont dans `docs/Rapport_avancement_FireWatch.pdf`.

## Contenu

| Dossier | Rôle |
|---|---|
| `firewatch-v2/` | Programme complet (v2) : `firewatch.py` et ses modules, tableau de bord, écran LCD, IA, tests |
| `firewatch-v2/ia/` | Notebooks d'entraînement YOLOv8n (Colab, Kaggle) et modèle NCNN (`modele_feu_ncnn.zip`) |
| `docs/` | Fiche projet, guide de réalisation, liste du matériel, rapport d'avancement |
| `schemas/` | Brochage GPIO, alimentation, montages, maquette 3D |
| `images_materiel/` | Photos des composants (Wikimedia, crédits dans `credits.json`) |
| `tests_firewatch/` | Premiers scripts de test par composant (v1) et croquis Arduino |
| `firewatch-zones/` | Version 1 abandonnée : tour rotative sur 4 zones |

### Fichiers de `firewatch-v2/`

| Fichier | Rôle |
|---|---|
| `firewatch.py` | Programme principal : lecture des capteurs, 4 situations, alertes |
| `gaz.py` | MQ-2 via l'Arduino, apprentissage de l'air normal |
| `capteurs.py` | DHT22 et écran OLED |
| `ia_feu.py` | Détection feu / fumée YOLOv8n avec `ncnn` (environ 20 img/s sur le Pi 5) |
| `dashboard.py`, `dashboard.html` | Tableau de bord web (port 5000) avec vidéo IA en direct |
| `ecran_lcd.py` | Mini tableau de bord et caméra en direct sur le LCD 3,5" |
| `appel_telegram.py` | Appel Telegram depuis un second compte |
| `regler_heure.sh` | Règle l'heure au démarrage depuis un en-tête HTTP (réseau sans NTP) |
| `firewatch.service` | Service systemd utilisateur (démarrage automatique) |
| `test_*.py` | Tests unitaires des composants |

## Installation sur le Pi

```bash
sudo apt install python3-picamera2 ffmpeg
python3 -m venv --system-site-packages ~/firewatch/venv
source ~/firewatch/venv/bin/activate
pip install gpiozero flask pyserial luma.oled numpy pillow ncnn edge-tts
cd ~/firewatch/v2 && unzip modele_feu_ncnn.zip -d modele_feu_ncnn_model
```

Créer un fichier `.env` à côté de `firewatch.py` (il ne doit jamais être publié) :

```
TELEGRAM_TOKEN=...
TELEGRAM_CHAT=...
```

Réglages optionnels dans `.env` : `GAZ_PREALERTE` (80), `GAZ_DANGER` (200), `GAZ_CHAUFFE` (60 s), `HUM_DANGER` (80), `TEMP_DANGER` (45), `IA_SEUIL` (0.45), `LCD_ROTATION` (90), et pour l'appel `TG_API_ID`, `TG_API_HASH`, `TG_CALL_USER`.

## Lancer

```bash
cp firewatch.service ~/.config/systemd/user/
systemctl --user enable --now firewatch
sudo bash regler_heure.sh installer      # une seule fois
```

Tableau de bord : `http://<IP du Pi>:5000`. Journal : `sudo journalctl _SYSTEMD_USER_UNIT=firewatch.service -f`.

Tester un composant seul : arrêter le service (`systemctl --user stop firewatch`), puis par exemple `python3 test_flamme.py`.

## Avancement

| Élément | État |
|---|---|
| Flamme IR, LED, buzzer, DHT22, OLED, LCD | ✅ validé |
| MQ-2 via Arduino | ✅ validé |
| Caméra + IA YOLOv8n (NCNN) | ✅ validé (mAP50 ≈ 0,72) ; réentraînement en cours |
| Alertes Telegram (texte, photo, voix, appel) | ✅ validé |
| Tableau de bord web et LCD avec caméra en direct | ✅ validé |
| Module GSM SIM800L | ❌ abandonné, remplacé par Telegram |

Ne jamais appeler le 15 pendant les tests : utiliser le numéro d'un membre de l'équipe.

## Équipe

- HADI Mohamed
- SAMID Oussama
