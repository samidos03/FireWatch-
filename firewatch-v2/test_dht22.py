"""Test du DHT22 (DATA broche 16 = GPIO23), lu par le pilote du noyau :
dans /boot/firmware/config.txt -> dtoverlay=dht11,gpiopin=23 (puis redémarrer)."""
import glob
import time

fichiers = glob.glob("/sys/bus/iio/devices/iio:device*/in_temp_input")
if not fichiers:
    raise SystemExit("Capteur absent : ajouter dtoverlay=dht11,gpiopin=23 dans /boot/firmware/config.txt puis sudo reboot")
dossier = fichiers[0].rsplit("/", 1)[0]
print("Capteur :", dossier, "(Ctrl+C pour arrêter)")

while True:
    try:
        t = int(open(dossier + "/in_temp_input").read()) / 1000
        h = int(open(dossier + "/in_humidityrelative_input").read()) / 1000
        print(f"{time.strftime('%H:%M:%S')}  Température : {t:.1f} °C   Humidité : {h:.1f} %")
    except OSError:
        print(f"{time.strftime('%H:%M:%S')}  lecture ratée (normal de temps en temps)")
    time.sleep(3)
