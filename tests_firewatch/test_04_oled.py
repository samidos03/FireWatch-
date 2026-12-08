"""Test 4 - L'écran OLED affiche « FireWatch OK » et un compteur pendant 10 s.

Avant : la commande `i2cdetect -y 1` doit montrer 3c.
"""
from time import sleep

from luma.core.interface.serial import i2c
from luma.core.render import canvas
from luma.oled.device import ssd1306

from broches import OLED_ADRESSE

ecran = ssd1306(i2c(port=1, address=OLED_ADRESSE))
for i in range(10, 0, -1):
    with canvas(ecran) as dessin:
        dessin.rectangle(ecran.bounding_box, outline="white")
        dessin.text((10, 10), "FireWatch OK", fill="white")
        dessin.text((10, 30), "Zone B   95 deg", fill="white")
        dessin.text((10, 45), f"Fin dans {i} s", fill="white")
    sleep(1)
ecran.clear()
print("Test terminé : le texte devait être lisible à l'écran.")
