"""Test 7b - Servo à rotation continue SM-S4303R (360°).

Ce servo ne va pas à un angle : l'impulsion règle sa VITESSE et son SENS.
1,5 ms = arrêt, 1,0 ms = pleine vitesse dans un sens, 2,0 ms = dans l'autre.
Alimentation : LM2596 réglé à 5,0 V, jamais le 5 V du Pi.

Étape 1 : « arrêt » pendant 5 s. S'il tourne quand même, tournez la petite vis
de réglage (trou sous le boîtier) jusqu'à ce qu'il s'arrête complètement.
"""
from time import sleep

from gpiozero import Servo

from broches import SERVO

servo = Servo(SERVO, min_pulse_width=0.001, max_pulse_width=0.002)

for valeur, texte, duree in (
    (0, "ARRÊT (1,5 ms) : il doit être immobile, sinon réglez la vis", 5),
    (0.3, "lent, sens 1", 2),
    (0, "arrêt", 1),
    (-0.3, "lent, sens 2", 2),
    (0, "arrêt", 1),
    (1, "rapide, sens 1", 1),
    (0, "arrêt", 1),
):
    print(f"valeur={valeur:+.1f}  {texte}")
    servo.value = valeur
    sleep(duree)

servo.detach()   # coupe le signal
print("Test terminé.")
