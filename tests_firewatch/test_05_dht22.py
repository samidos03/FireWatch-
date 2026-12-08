"""Test 5 - Lecture du DHT22 (température et humidité), 5 mesures espacées de 3 s.

Une erreur de lecture de temps en temps est normale avec ce capteur.
"""
from time import sleep

import adafruit_dht
import board

from broches import DHT22

capteur = adafruit_dht.DHT22(getattr(board, f"D{DHT22}"))
reussies = 0
for essai in range(1, 6):
    try:
        print(f"Mesure {essai} : {capteur.temperature:.1f} °C   {capteur.humidity:.1f} %")
        reussies += 1
    except RuntimeError as erreur:
        print(f"Mesure {essai} : lecture ratée ({erreur}), on réessaie")
    sleep(3)
capteur.exit()
print(f"Test terminé : {reussies}/5 mesures réussies (au moins 3 attendues).")
