"""Affectation des broches FireWatch (numéros GPIO BCM, version Raspberry Pi 5).

Même affectation que le tableau de câblage du guide de réalisation.
"""
import os

# lgpio (pilote GPIO du Pi 5) crée ses fichiers de travail dans le dossier courant ;
# on lui donne /tmp pour éviter l'erreur « Can't set permissions ... .lgd-nfy ».
os.environ.setdefault("LG_WD", "/tmp")

# Sorties
LED_ZONES = {"A": 5, "B": 6, "C": 13, "D": 19}   # broches physiques 29, 31, 33, 35
LED_VERTE = 12                                   # broche 32
BUZZER = 23                                      # broche 16 (via transistor)
SERVO = 18                                       # broche 12

# Entrées
BOUTON_ACK = 20                                  # broche 38
BOUTON_MODE = 21                                 # broche 40
BOUTON_SUIVANT = 16                              # broche 36
FLAMME_DO = 17                                   # broche 11 (sortie numérique du KY-026)
DHT22 = 25                                       # broche 22

# Bus et périphériques
OLED_ADRESSE = 0x3C                              # I2C : SDA broche 3, SCL broche 5
PORT_ARDUINO = "/dev/ttyACM0"                    # Arduino Uno en USB
VITESSE_ARDUINO = 115200
PORT_GSM = "/dev/ttyAMA0"                        # SIM800L : TX broche 8, RX broche 10
VITESSE_GSM = 9600
CAMERA_INDEX = 0                                 # caméra USB -> /dev/video0

# Réglage du servo SG90 (à ajuster si la tête ne vise pas exactement 0° et 180°)
SERVO_MIN_PULSE = 0.0005
SERVO_MAX_PULSE = 0.0024
