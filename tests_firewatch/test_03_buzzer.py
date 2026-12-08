"""Test 3 - Le buzzer fait 5 bips courts puis un bip long."""
from time import sleep

from gpiozero import Buzzer

from broches import BUZZER

buzzer = Buzzer(BUZZER)
print("5 bips courts...")
buzzer.beep(on_time=0.2, off_time=0.2, n=5, background=False)
sleep(0.5)
print("1 bip long...")
buzzer.on()
sleep(1)
buzzer.off()
print("Test terminé.")
