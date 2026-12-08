"""Test 9 - La voix IA (Piper) prononce le message d'alerte sur l'adaptateur audio USB.

Avant : brancher l'adaptateur USB-C -> jack avec un casque, et télécharger la voix :
  mkdir -p ~/firewatch/voices && cd ~/firewatch/voices
  wget https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx
  wget https://huggingface.co/rhasspy/piper-voices/resolve/main/fr/fr_FR/siwis/medium/fr_FR-siwis-medium.onnx.json
"""
import re
import subprocess
from pathlib import Path

VOIX = Path.home() / "firewatch" / "voices" / "fr_FR-siwis-medium.onnx"
MESSAGE = ("Alerte incendie de forêt. Feu détecté dans la zone B, direction nord-est. "
           "Ceci est un appel automatique du système FireWatch.")


def carte_usb():
    """Numéro de la première carte son USB listée par `aplay -l`."""
    sortie = subprocess.run(["aplay", "-l"], capture_output=True, text=True).stdout
    for ligne in sortie.splitlines():
        match = re.match(r"card (\d+):.*USB", ligne)
        if match:
            return match.group(1)
    raise SystemExit("Aucune carte son USB trouvée : branchez l'adaptateur USB-C -> jack.\n" + sortie)


if not VOIX.exists():
    raise SystemExit(f"Voix introuvable : {VOIX} (voir les commandes wget en haut du fichier)")
wav = Path("test_voix.wav")
subprocess.run(["piper", "-m", str(VOIX), "-f", str(wav)], input=MESSAGE, text=True, check=True)
carte = carte_usb()
print(f"Lecture sur la carte USB n°{carte}...")
subprocess.run(["aplay", "-D", f"plughw:{carte},0", str(wav)], check=True)
print("Test terminé : la phrase devait être claire dans le casque.")
