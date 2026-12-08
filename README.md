# FireWatch

Détection de feux de forêt par zone sur Raspberry Pi 5 (PFM, Master IA M1, FSSM, 2026/2027).

Tour rotative (servo SG90 + capteur de flamme IR + caméra USB) couvrant 4 zones de 45°, capteurs fixes MQ-2 et DHT22, signalisation locale (OLED, 5 LEDs, buzzer, 3 boutons), fusion IA (vision + RandomForest) et appel vocal automatique via SIM800L et Piper TTS.

## Contenu

| Dossier | Rôle |
|---|---|
| `tests_firewatch/` | Scripts de test du matériel, un par composant (voir `LISEZMOI.md`) et croquis Arduino |
| `firewatch-zones/` | Première version du programme complet (pas encore adaptée au câblage final) |
| `schemas/` | Brochage GPIO, alimentation, montages, maquette 3D, fiche de montage pas à pas (`montage1_leds.html`) |
| `images_materiel/` | Photos des composants (Wikimedia, crédits dans `credits.json`) |
| `docs/` | Fiche projet, guide de réalisation, liste du matériel |

## Avancement du montage

| # | Montage | État |
|---|---|---|
| 1 | 5 LEDs (broches 29, 31, 32, 33, 35) | ✅ validé |
| 2 | Écran OLED I2C (broches 1, 3, 5, 9) | ✅ validé |
| 3 | 3 boutons (broches 36, 38, 40) | ✅ validé |
| 4 | Buzzer via transistor NPN (broches 16 et 4) | ✅ validé |
| 5 | DHT22 | ✅ validé |
| 6 | Arduino : flamme + fumée (USB + DO flamme sur broche 11) | ✅ câblé et lecture OK ; tests télécommande et alcool à faire |
| 7 | Servo SM-S4303R à rotation continue (signal broche 12, LM2596 à 5,0 V) | en cours |
| 8 | Caméra USB | à faire |
| 9 | Voix IA (Piper) | à faire |
| 10 | GSM SIM800L | à faire |

## Lancer un test sur le Pi

```bash
cd ~/firewatch && source venv/bin/activate && cd tests_firewatch
python3 test_01_leds.py
```

Ne jamais appeler le 15 pendant les tests : utiliser le numéro d'un membre de l'équipe.

## Equipe
- HADI Mohamed
- SAMID Oussama
