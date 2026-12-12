"""Capteur de gaz / fumée MQ-2 lu par l'Arduino Uno (le Pi n'a pas d'entrée analogique).

Arduino : croquis firewatch_capteurs.ino, MQ-2 AO -> A1, VCC -> 5V, GND -> GND.
Il envoie par USB une ligne "a0;a1" toutes les 50 ms (valeurs 0 à 1023) ; on lit la 2e valeur.
Le MQ-2 doit chauffer ~2 minutes après la mise sous tension avant d'être fiable.
Test seul :  python3 gaz.py
"""
import glob
import threading
import time


class CapteurGaz:
    def __init__(self, seuil=400, chauffe=120, baud=115200):
        self.valeur = None
        self.base = None            # valeur normale de l'air (apprise pendant le préchauffage, puis suivie lentement)
        self.derniere = 0.0
        self.seuil, self.chauffe = seuil, chauffe
        self.debut = time.time()
        self.baud = baud
        self.port = None
        threading.Thread(target=self._boucle, daemon=True).start()
        print(f"Gaz MQ-2 : recherche de l'Arduino en USB (seuil {seuil}, chauffe {chauffe} s)")

    def _ouvrir(self):
        """Ouvre le port de l'Arduino ; réessaie tant qu'il n'est pas branché."""
        import serial
        while True:
            ports = sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))
            if ports:
                try:
                    port = serial.Serial(ports[0], self.baud, timeout=1)
                    time.sleep(2)                      # l'Arduino redémarre à l'ouverture du port
                    port.reset_input_buffer()
                    print("Gaz MQ-2 : Arduino connecté sur", ports[0])
                    self.debut = time.time()           # le capteur recommence à chauffer
                    return port
                except Exception as e:
                    print("Gaz MQ-2 :", e)
            time.sleep(5)

    def _boucle(self):
        try:
            import serial  # noqa: F401
        except ImportError:
            print("(Gaz MQ-2 : installer pyserial  ->  pip install pyserial)")
            return
        lissage = None
        while True:
            if self.port is None:
                self.port, lissage = self._ouvrir(), None
            try:
                ligne = self.port.readline().decode(errors="ignore").strip()
            except Exception:
                print("Gaz MQ-2 : Arduino débranché")
                self.port = None
                continue
            morceaux = ligne.split(";")
            if len(morceaux) == 2 and morceaux[1].isdigit():
                v = int(morceaux[1])
                lissage = v if lissage is None else 0.8 * lissage + 0.2 * v   # moyenne glissante
                self.valeur, self.derniere = round(lissage), time.time()
                if self.en_chauffe or self.base is None:
                    self.base = lissage
                elif lissage < self.base + 40:              # air calme : la référence suit lentement
                    self.base = 0.98 * self.base + 0.02 * lissage

    @property
    def valide(self):
        return self.valeur is not None and time.time() - self.derniere < 5

    @property
    def en_chauffe(self):
        return time.time() - self.debut < self.chauffe

    @property
    def hausse(self):
        """Augmentation du gaz par rapport à l'air normal."""
        return round(self.valeur - self.base) if self.valide and self.base is not None else 0

    @property
    def alerte(self):
        return self.valide and not self.en_chauffe and self.hausse >= self.seuil

    def etat(self):
        return {"actif": self.valide, "valeur": self.valeur if self.valide else None, "seuil": self.seuil,
                "base": round(self.base) if self.base is not None else None, "hausse": self.hausse,
                "chauffe": self.en_chauffe, "alerte": self.alerte,
                "pourcent": round(100 * self.valeur / 1023) if self.valide else None}


if __name__ == "__main__":
    g = CapteurGaz(chauffe=0)
    try:
        while True:
            time.sleep(1)
            e = g.etat()
            print(f"MQ-2 : {e['valeur']}  normal {e['base']}  hausse +{e['hausse']}  {'ALERTE GAZ' if e['alerte'] else ''}")
    except KeyboardInterrupt:
        pass
