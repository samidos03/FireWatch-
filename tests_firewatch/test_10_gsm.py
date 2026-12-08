"""Test 10 - Module GSM SIM800L V2.0 : réponse, carte SIM, signal et réseau.

Usage :
  python3 test_10_gsm.py                      -> vérifications seulement (aucun appel)
  python3 test_10_gsm.py --appel 06XXXXXXXX   -> appel de test de 20 s vers un membre de l'équipe

Les numéros d'urgence (15, 19, 112, 150, 177, 190...) sont refusés : on ne les appelle JAMAIS pour un test.
"""
import argparse
import re
import time

import serial

from broches import PORT_GSM, VITESSE_GSM

NUMEROS_INTERDITS = {"15", "19", "112", "150", "177", "190", "911", "141"}


def commande(gsm, texte, attente=1.0):
    gsm.reset_input_buffer()
    gsm.write((texte + "\r").encode())
    time.sleep(attente)
    reponse = gsm.read(gsm.in_waiting or 1).decode(errors="ignore").strip()
    print(f"> {texte}\n{reponse}\n")
    return reponse


parser = argparse.ArgumentParser()
parser.add_argument("--appel", help="numéro d'un membre de l'équipe (jamais un numéro d'urgence)")
args = parser.parse_args()

with serial.Serial(PORT_GSM, VITESSE_GSM, timeout=1) as gsm:
    if "OK" not in commande(gsm, "AT"):
        raise SystemExit("Pas de réponse : vérifier 5V/GND, VDD au 3,3 V, RXD->broche 8, TXD->broche 10.")
    commande(gsm, "ATE0")                         # pas d'écho
    commande(gsm, "AT+CPIN?")                     # READY = SIM prête (PIN désactivé)
    csq = commande(gsm, "AT+CSQ")                 # qualité du signal : 10 à 31 = correct
    creg = commande(gsm, "AT+CREG?", 2)           # 0,1 ou 0,5 = enregistré sur le réseau
    signal = re.search(r"\+CSQ: (\d+)", csq)
    print("Signal :", signal.group(1) if signal else "?", "(10 ou plus attendu)")
    print("Réseau :", "OK" if re.search(r"\+CREG: \d,(1|5)", creg) else "NON enregistré (réseau 2G ?)")

    if args.appel:
        numero = re.sub(r"[^\d+]", "", args.appel)
        if numero.lstrip("+") in NUMEROS_INTERDITS or len(numero.lstrip("+")) < 9:
            raise SystemExit(f"Numéro refusé pour un test : {args.appel}")
        commande(gsm, f"ATD{numero};", 2)
        print("Appel en cours pendant 20 s...")
        time.sleep(20)
        commande(gsm, "AT+CLCC")                  # état de l'appel
        commande(gsm, "ATH")                      # raccrocher
print("Test terminé.")
