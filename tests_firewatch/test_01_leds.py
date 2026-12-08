"""Test 1 - Les 5 LEDs s'allument l'une après l'autre (zones A, B, C, D puis verte)."""
from time import sleep

from gpiozero import LED

from broches import LED_VERTE, LED_ZONES

leds = [(f"zone {nom}", LED(pin)) for nom, pin in LED_ZONES.items()] + [("verte", LED(LED_VERTE))]
for nom, led in leds:
    print(f"LED {nom} allumée")
    led.on()
    sleep(1)
    led.off()
print("Toutes allumées 2 s...")
for _, led in leds:
    led.on()
sleep(2)
print("Test terminé : chaque LED doit s'être allumée une fois.")
