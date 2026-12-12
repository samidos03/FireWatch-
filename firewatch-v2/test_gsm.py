"""Test du module GSM SIM800L par commandes AT (UART du Pi : broches 8 et 10).

Usage :  python3 test_gsm.py            -> vérifie le module, la carte SIM et le réseau
         python3 test_gsm.py appel      -> appelle le numéro GSM_NUMBER du fichier .env (20 s)
Ne jamais mettre le 15 ou un numéro d'urgence : utiliser le numéro d'un membre de l'équipe.
"""
import os
import sys
import time

import serial

PORT = "/dev/ttyAMA0"          # UART0 du Pi 5 (broches 8 TX / 10 RX), activé par dtparam=uart0=on

env = {}
fichier_env = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(fichier_env):
    for ligne in open(fichier_env, encoding="utf-8"):
        if "=" in ligne:
            k, v = ligne.strip().split("=", 1)
            env[k] = v

gsm = serial.Serial(PORT, 9600, timeout=1)


def at(commande, attente=1.0):
    gsm.reset_input_buffer()
    gsm.write((commande + "\r").encode())
    time.sleep(attente)
    reponse = gsm.read(gsm.in_waiting or 1).decode(errors="ignore").strip()
    print(f"{commande:12s} -> {reponse.replace(chr(13), ' ').replace(chr(10), ' ')}")
    return reponse


if "OK" not in at("AT"):
    print("\nPas de réponse : vérifier TX/RX croisés, GND commun, alimentation 4 V, uart0 activé.")
    sys.exit(1)
at("ATE0")                      # pas d'écho
at("AT+CCID")                   # numéro de la carte SIM (absent = SIM mal insérée)
at("AT+CPIN?")                  # READY = SIM sans code PIN
at("AT+CSQ")                    # qualité du signal : 10 à 31 = bon, 99 = pas de réseau
at("AT+CREG?")                  # ,1 ou ,5 = enregistré sur le réseau
at("AT+COPS?")                  # nom de l'opérateur

if len(sys.argv) > 1 and sys.argv[1] == "appel":
    numero = env.get("GSM_NUMBER", "")
    if not numero or numero.lstrip("+").lstrip("0") in ("15", "19", "150", "112", "177"):
        print("Mettre GSM_NUMBER=+2126XXXXXXXX (membre de l'équipe) dans .env")
        sys.exit(1)
    at(f"ATD{numero};", 2)      # lance l'appel vocal
    print("Appel en cours pendant 20 s...")
    time.sleep(20)
    at("ATH")                   # raccroche
