"""Test 2 - Appuyer sur chaque bouton : son nom s'affiche. Ctrl+C pour quitter."""
from signal import pause

from gpiozero import Button

from broches import BOUTON_ACK, BOUTON_MODE, BOUTON_SUIVANT

boutons = {"ACK": Button(BOUTON_ACK), "MODE": Button(BOUTON_MODE), "SUIVANT": Button(BOUTON_SUIVANT)}
for nom, bouton in boutons.items():
    bouton.when_pressed = lambda n=nom: print(f"Bouton {n} appuyé")
    bouton.when_held = lambda n=nom: print(f"Bouton {n} maintenu (appui long)")
print("Appuyez sur ACK, MODE puis SUIVANT (Ctrl+C pour quitter)...")
pause()
