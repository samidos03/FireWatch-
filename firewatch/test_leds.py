"""Test des deux LED : verte = GPIO12 (broche 32), rouge = GPIO16 (broche 36)."""
from time import sleep

from gpiozero import LED

verte, rouge = LED(12), LED(16)
for _ in range(3):
    verte.on(); rouge.off(); print("VERTE"); sleep(1)
    verte.off(); rouge.on(); print("ROUGE"); sleep(1)
verte.off(); rouge.off()
print("Test terminé")
