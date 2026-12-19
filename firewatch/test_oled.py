"""Test de l'écran OLED SSD1306 (I2C bus 1 : SDA broche 3, SCL broche 5)."""
import time

from luma.core.interface.serial import i2c
from luma.core.render import canvas
from luma.oled.device import ssd1306

for adresse in (0x3C, 0x3D):
    try:
        oled = ssd1306(i2c(port=1, address=adresse), width=128, height=64)
        print(f"OLED trouvé à l'adresse 0x{adresse:02X}")
        break
    except Exception:
        oled = None
if oled is None:
    raise SystemExit("OLED introuvable : vérifier les fils et lancer  i2cdetect -y 1")

for i in range(10):
    with canvas(oled) as d:
        d.text((0, 0), "FIREWATCH", fill="white")
        d.line((0, 11, 127, 11), fill="white")
        d.text((0, 20), "Test OLED OK", fill="white")
        d.text((0, 40), time.strftime("%H:%M:%S"), fill="white")
    time.sleep(1)
print("Test terminé")
