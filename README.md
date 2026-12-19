<p align="center">
  <img src="docs/images/logo_fssm.png" height="80" alt="FSSM - Université Cadi Ayyad">
  &nbsp;&nbsp;&nbsp;
  <img src="docs/images/logo_firewatch.jpg" height="80" alt="FireWatch">
</p>

# FireWatch

Détection d'incendie de forêt sur Raspberry Pi 5. Projet de fin de module « Introduction aux systèmes embarqués », Master IA M1, FSSM Marrakech, 2026/2027. Encadrant : Pr. ABOUHILAL Abdelmoula. Groupe 6 : Oussama SAMID et Mohamed HADI.

**Version actuelle : `firewatch-v2/`.** Une station fixe surveille une zone prédéfinie : capteur de flamme IR, gaz MQ-2, DHT22 et caméra avec IA (YOLOv8n). Elle signale localement (LED, buzzer, écrans OLED et LCD) et alerte sur Telegram (texte, photo, message vocal, appel).

> Le même principe s'applique à plusieurs zones (un poste par zone) ou à une caméra qui balaie 180°.

<p align="center"><img src="docs/images/00_prototype.jpg" width="620" alt="Prototype FireWatch"></p>
<p align="center"><i>Le prototype : écran LCD 3,5", LED verte et rouge, buzzer, écran OLED, caméra et capteurs en façade.</i></p>

## Principe de fonctionnement

FireWatch suit quatre étapes en boucle, toutes les 0,2 s, sans envoyer d'image sur Internet pour l'analyse :

1. **Mesurer** : flamme IR (GPIO), gaz MQ-2 (via l'Arduino), température et humidité (DHT22), image de la caméra.
2. **Voir** : l'IA YOLOv8n cherche du feu et de la fumée dans chaque image (environ 20 images/s).
3. **Décider** : une machine à 4 états choisit le niveau d'alerte, avec des temporisations contre les fausses alertes.
4. **Alerter** : LED, buzzer, écrans, et Telegram (message, photo, vocal avec la zone, l'heure et la position GPS, appel).

<p align="center"><img src="docs/images/01_chaine_fonctionnelle.png" width="760" alt="Chaîne fonctionnelle"></p>

## Les 4 situations

| Situation | Déclencheur | Réaction |
|---|---|---|
| Normal | rien | LED verte |
| Pré-alerte | hausse de gaz ≥ +80 par rapport à l'air normal appris | message Telegram + message vocal |
| Danger | gaz ≥ +200, humidité ≥ 80 %, température ≥ 45 °C ou fumée vue par l'IA | message + photo + message vocal |
| Feu | flamme vue par le capteur IR ou par l'IA (confirmé si les deux) | tout + buzzer, LED rouge et appel Telegram |

La photo envoyée est l'image où l'IA a le mieux vu le feu dans les 10 dernières secondes.

Pour éviter les fausses alertes : un niveau doit rester stable 3 s, le risque redescend après 30 s de calme, le feu se termine après 10 s sans flamme. Le capteur IR doit voir la flamme 3 fois sur les 10 dernières lectures, l'IA 8 images sur 20. Les seuils de gaz sont relatifs à l'air normal appris au démarrage.

<p align="center"><img src="docs/images/05_machine_etats.png" width="760" alt="Machine à états"></p>
<p align="center"><img src="docs/images/06_organigramme.png" width="620" alt="Organigramme de la boucle principale"></p>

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

<p align="center"><img src="docs/images/02_cablage.jpg" width="700" alt="Câblage sur le Raspberry Pi 5"></p>
<p align="center"><img src="docs/images/03_schema_electrique.png" width="760" alt="Schéma électrique"></p>

Le Raspberry Pi n'a pas d'entrée analogique : l'Arduino Uno lit le MQ-2 et envoie la valeur par USB toutes les 50 ms. Les LED passent par des résistances de 330 Ω (environ 4 mA).

## Architecture logicielle

Programme en Python. `firewatch.py` contient la boucle principale et la machine à états ; l'IA, le tableau de bord web, la voix et l'envoi Telegram tournent dans des threads séparés. Un service systemd lance tout au démarrage.

<p align="center"><img src="docs/images/04_architecture_logicielle.png" width="760" alt="Architecture logicielle"></p>

## Partie IA

- **Modèle** : YOLOv8n (Ultralytics), 2 classes : fumée (0) et feu (1).
- **Données** : D-Fire, environ 21 000 images annotées (licence CC0), version Kaggle « smoke-fire-detection-yolo ».
- **Entraînement** : Google Colab / Kaggle, images 416 px, 50 époques, arrêt anticipé. mAP50 ≈ 0,72.
- **Sur le Pi** : export NCNN (pas de PyTorch à installer), environ 20 images/s ; seuil de confiance 0,45.
- **Fusion** : feu « confirmé » quand le capteur IR et l'IA sont d'accord.

<p align="center"><img src="docs/images/07_pipeline_ia.png" width="760" alt="Chaîne d'inférence IA"></p>
<p align="center"><img src="docs/images/08_entrainement_colab.jpg" width="700" alt="Entraînement dans Colab"></p>
<p align="center"><i>Images D-Fire annotées pendant l'entraînement dans Google Colab.</i></p>

## Résultats

<table>
<tr>
<td align="center"><img src="docs/images/09_alerte_telegram.jpg" width="260"><br><i>Alerte reçue sur Telegram : texte, photo annotée, vocal</i></td>
<td align="center"><img src="docs/images/09_lcd_normal.jpg" width="300"><br><i>Écran LCD en état normal</i><br><br><img src="docs/images/09_test_briquet.jpg" width="300"><br><i>Test au briquet, à distance de la maquette</i></td>
</tr>
</table>

- 10 composants sur 11 validés en test unitaire (le module GSM SIM800L a été remplacé par Telegram).
- Les scénarios normal, gaz, fumée et flamme déclenchent le bon niveau d'alerte.
- MQ-2 : environ 181 en air normal, 795 avec un briquet. Flamme détectée en environ 2 s par l'IR.
- IA : feu détecté jusqu'à 82 %, fumée jusqu'à 71 %.

Le schéma complet et les tests unitaires sont aussi dans `docs/Rapport_avancement_FireWatch.pdf`.

## Planning (4 jours)

Jour 1 : câblage et test de chaque composant. Jours 2 et 3 : programmation (capteurs, écrans, machine à états, alertes Telegram, tableau de bord). Jour 4 : modèle IA, tests et vérification.

<p align="center"><img src="docs/images/10_planning.png" width="760" alt="Planning"></p>

## Contenu

| Dossier | Rôle |
|---|---|
| `firewatch-v2/` | Programme complet (v2) : `firewatch.py` et ses modules, tableau de bord, écran LCD, IA, tests |
| `firewatch-v2/ia/` | Notebooks d'entraînement YOLOv8n (Colab, Kaggle) et modèle NCNN (`modele_feu_ncnn.zip`) |
| `docs/` | Rapport d'avancement |
| `docs/images/` | Photos du prototype, schémas et figures de ce README |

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

## Perspectives

- Module GSM (SMS et appel sans Wi-Fi), en complément de Telegram.
- Tête rotative motorisée (servomoteur ou moteur pas à pas) pour surveiller plusieurs zones.
- Réseau de postes LoRa, énergie solaire, vision de nuit / thermique.

Ne jamais appeler le 15 pendant les tests : utiliser le numéro d'un membre de l'équipe.

## Équipe

- SAMID Oussama
- HADI Mohamed

Groupe 6, Master IA M1, Faculté des Sciences Semlalia, Université Cadi Ayyad, Marrakech. Encadrant : Pr. ABOUHILAL Abdelmoula.
