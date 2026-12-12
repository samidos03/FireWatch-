"""DHT22 (température / humidité) et écran OLED SSD1306 pour FireWatch v2.

DHT22 : lu par le pilote du noyau Linux (dans /boot/firmware/config.txt : dtoverlay=dht11,gpiopin=23).
        Ce pilote gère aussi le DHT22 ; c'est la méthode la plus fiable sur le Raspberry Pi 5.
OLED  : SSD1306 128x64 en I2C (bus 1, adresse 0x3C ou 0x3D), bibliothèque luma.oled.
"""
import glob
import threading
import time


class DHT22:
    """Lit le DHT22 toutes les 3 s en arrière-plan ; garde la dernière bonne mesure."""

    def __init__(self, periode=3.0):
        self.temperature = None
        self.humidite = None
        self.derniere = 0.0
        self.periode = periode
        self.dossier = next(iter(glob.glob("/sys/bus/iio/devices/iio:device*/in_temp_input")), "")
        self.dossier = self.dossier.rsplit("/", 1)[0] if self.dossier else ""
        if self.dossier:
            threading.Thread(target=self._boucle, daemon=True).start()
            print("DHT22 prêt :", self.dossier)
        else:
            print("(DHT22 absent : ajouter dtoverlay=dht11,gpiopin=23 puis redémarrer)")

    def _lire(self, nom):
        with open(f"{self.dossier}/{nom}") as f:
            return int(f.read().strip()) / 1000.0

    def _boucle(self):
        while True:
            try:                                  # le capteur rate parfois une lecture : on réessaie
                t, h = self._lire("in_temp_input"), self._lire("in_humidityrelative_input")
                if -40 <= t <= 80 and 0 <= h <= 100:
                    self.temperature, self.humidite, self.derniere = round(t, 1), round(h, 1), time.time()
            except OSError:
                pass
            time.sleep(self.periode)

    @property
    def valide(self):
        return self.temperature is not None and time.time() - self.derniere < 60


class Ecran:
    """Écran OLED : état du système, température, humidité, heure."""

    def __init__(self):
        self.oled = None
        self.adresse = None
        self.erreurs = 0
        self._connecter()
        if not self.oled:
            print("(OLED non détecté : vérifier SDA broche 3, SCL broche 5, i2cdetect -y 1)")

    def _connecter(self):
        try:
            from luma.core.interface.serial import i2c
            from luma.oled.device import ssd1306
        except ImportError:
            print("(OLED : installer luma.oled)")
            return
        for adresse in ((self.adresse,) if self.adresse else (0x3C, 0x3D)):
            try:
                self.oled = ssd1306(i2c(port=1, address=adresse), width=128, height=64)
                if not self.adresse:
                    print(f"OLED prêt (I2C 0x{adresse:02X})")
                self.adresse = adresse
                return
            except Exception:
                continue

    def afficher(self, feu, temperature, humidite, ip="", risque=""):
        if not self.oled:
            if self.adresse:                      # l'écran a eu un raté : on le réinitialise
                self._connecter()
            if not self.oled:
                return
        from luma.core.render import canvas
        try:
            with canvas(self.oled) as d:
                d.text((0, 0), "FIREWATCH  " + time.strftime("%H:%M:%S"), fill="white")
                d.line((0, 11, 127, 11), fill="white")
                if feu:
                    d.rectangle((0, 14, 127, 34), fill="white")
                    d.text((22, 19), "!! ALERTE FEU !!", fill="black")
                elif risque:
                    d.rectangle((0, 14, 127, 34), outline="white")
                    d.text((34 if risque == "DANGER" else 22, 19), f"! {risque.replace('É', 'E')} !", fill="white")
                else:
                    d.text((10, 19), "Zone A : NORMAL", fill="white")
                t = f"{temperature:.1f} C" if temperature is not None else "--"
                h = f"{humidite:.0f} %" if humidite is not None else "--"
                d.text((0, 40), f"Temp : {t}", fill="white")
                d.text((0, 52), f"Hum  : {h}   {ip}", fill="white")
        except Exception as e:                    # raté I2C (parasite du buzzer, faux contact) : on réessaie
            self.erreurs += 1
            if self.erreurs <= 3 or self.erreurs % 50 == 0:
                print(f"OLED : {e} (réinitialisation)")
            self.oled = None

    def eteindre(self):
        if self.oled:
            try:
                self.oled.clear()
            except Exception:
                pass
