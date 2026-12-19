"""Test du buzzer : + sur la broche 38 (GPIO20), - sur la ligne bleue."""
from time import sleep

from gpiozero import Buzzer

buzzer = Buzzer(20)
for _ in range(3):
    print("BIP"); buzzer.on(); sleep(0.3); buzzer.off(); sleep(0.5)
print("Test terminé")
