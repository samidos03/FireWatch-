"""Test 6 - Capteur de flamme KY-026 et capteur de gaz MQ-2, lus par l'Arduino Uno.

Avant : téléverser arduino/firewatch_capteurs dans l'Arduino et le brancher en USB.
Affiche pendant 30 s : valeur flamme (A0), valeur fumée (A1), état DO du KY-026.
Approchez un briquet : la valeur flamme change (elle baisse) et DO passe à « FLAMME ».
Le MQ-2 doit chauffer 3 minutes avant de donner des valeurs stables.
"""
import time

import serial
from gpiozero import DigitalInputDevice

from broches import FLAMME_DO, PORT_ARDUINO, VITESSE_ARDUINO

# Sortie DO à collecteur ouvert : résistance de tirage du Pi activée.
# Avec pull_up=True, value vaut 1 quand la broche est à 0 (flamme détectée).
flamme_do = DigitalInputDevice(FLAMME_DO, pull_up=True)
with serial.Serial(PORT_ARDUINO, VITESSE_ARDUINO, timeout=1) as arduino:
    time.sleep(2)                      # l'Arduino redémarre à l'ouverture du port
    arduino.reset_input_buffer()
    fin = time.time() + 30
    while time.time() < fin:
        ligne = arduino.readline().decode(errors="ignore").strip()
        if ";" not in ligne:
            continue
        flamme, fumee = ligne.split(";", 1)
        # Sur le KY-026, DO passe à 0 (LOW) quand une flamme est détectée
        etat = "FLAMME" if flamme_do.value == 1 else "-"
        print(f"flamme={flamme:>4}   fumee={fumee:>4}   DO={etat}")
        time.sleep(0.25)
print("Test terminé.")
