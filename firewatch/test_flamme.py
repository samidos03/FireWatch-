"""Test du capteur de flamme IR (D0 -> broche 11 = GPIO17). Ctrl+C pour arrêter.
Arrêter le service avant : systemctl --user stop firewatch"""
import time

from gpiozero import DigitalInputDevice

capteur = DigitalInputDevice(17, pull_up=None, active_state=True)   # ce module donne 1 quand il voit une flamme
print("Approchez un briquet allumé à 10-20 cm du capteur (Ctrl+C pour arrêter)")
while True:
    print(time.strftime("%H:%M:%S"), "🔥 FLAMME" if capteur.is_active else "rien")
    time.sleep(0.5)
