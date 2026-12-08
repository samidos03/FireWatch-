# Tests unitaires FireWatch (étape 2 du guide)

Un script par composant. On câble **un seul composant**, Pi éteint (`sudo poweroff`), puis on lance son test.

## Copier les tests sur le Pi (depuis PowerShell sur le PC)
```
scp -r "C:\Users\MSI\OneDrive\Bureau\MASTER IA\S EMB\PFM\tests_firewatch" firewatch@firewatch.local:~/firewatch/
```

## Lancer un test (sur le Pi, en SSH)
```
cd ~/firewatch && source venv/bin/activate && cd tests_firewatch
python3 test_01_leds.py
```

| Ordre | Script | Composant | Résultat attendu |
|---|---|---|---|
| 1 | test_01_leds.py | 5 LEDs | Chaque LED s'allume une fois |
| 2 | test_02_boutons.py | 3 boutons | Le nom du bouton s'affiche à l'appui |
| 3 | test_03_buzzer.py | Buzzer + transistor | 5 bips courts + 1 long |
| 4 | test_04_oled.py | OLED (i2cdetect : 3c) | « FireWatch OK » à l'écran |
| 5 | test_05_dht22.py | DHT22 | Au moins 3 mesures sur 5 |
| 6 | test_06_arduino_flamme_fumee.py | Arduino + KY-026 + MQ-2 | La valeur flamme change avec un briquet ; DO = FLAMME |
| 7 | test_07_servo.py | Servo SG90 (LM2596 n°1) | 0°, 45°, 90°, 135°, 180° puis retour à 90° |
| 7b | test_07b_servo_continu.py | Servo SM-S4303R à rotation continue (LM2596 à 5,0 V) | Immobile à l'arrêt (sinon régler la vis), puis tourne dans les deux sens |
| 8 | test_08_camera.py | Caméra USB | Photo test_camera.jpg |
| 9 | test_09_voix_ia.py | Adaptateur audio + Piper | Phrase claire dans le casque |
| 10 | test_10_gsm.py | SIM800L V2.0 + SIM | OK, SIM READY, signal ≥ 10, réseau OK |

Programme Arduino : ouvrir `arduino/firewatch_capteurs/firewatch_capteurs.ino` dans l'Arduino IDE, carte « Arduino Uno », Téléverser.

Appel de test : `python3 test_10_gsm.py --appel 06XXXXXXXX` (numéro d'un membre de l'équipe). Les numéros d'urgence sont refusés par le script.

Pour le rapport du 12 décembre : pour chaque test, une photo du montage, la sortie du terminal et les difficultés rencontrées.
