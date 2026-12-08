"""
Implémentation matérielle réelle (Raspberry Pi).

Bibliothèques : gpiozero (GPIO, MCP3008/SPI, servo), RPLCD (LCD I2C),
adafruit-circuitpython-dht (DHT22), sysfs 1-Wire (DS18B20).
"""
import glob
import logging
import threading
import time
from typing import Callable, Dict, Optional, Tuple

from gpiozero import Button, Buzzer, DigitalInputDevice, LED, MCP3008

from .. import config
from .base import BUZZ_ALARM, BUZZ_WARN, LED_FAST, LED_ON, LED_SLOW, Hardware

log = logging.getLogger(__name__)

W1_ROOT = "/sys/bus/w1/devices"


def _apply_led(led: LED, mode: str) -> None:
    """Applique un mode (off/on/slow/fast) à une LED gpiozero (clignotement en tâche de fond)."""
    if mode == LED_ON:
        led.on()
    elif mode == LED_SLOW:
        led.blink(on_time=0.5, off_time=1.5)
    elif mode == LED_FAST:
        led.blink(on_time=0.15, off_time=0.15)
    else:
        led.off()


class _DualButton:
    """Bouton poussoir distinguant appui court et appui long (maintien)."""

    def __init__(self, pin: int, hold_time: float = 2.0):
        self.button = Button(pin, pull_up=True, bounce_time=0.05, hold_time=hold_time)
        self._held = False
        self.on_short: Optional[Callable[[], None]] = None
        self.on_long: Optional[Callable[[], None]] = None
        self.button.when_pressed = self._pressed
        self.button.when_held = self._on_held
        self.button.when_released = self._released

    def _pressed(self):
        self._held = False

    def _on_held(self):
        self._held = True
        if self.on_long:
            self.on_long()

    def _released(self):
        if not self._held and self.on_short:
            self.on_short()


class RealHardware(Hardware):
    def __init__(self):
        self._zones = {z["id"]: z for z in config.ZONES}

        # Capteurs de flamme (sortie numérique DO du module LM393)
        self._flame = {
            zid: DigitalInputDevice(z["flame_pin"], pull_up=None, active_state=not config.FLAME_ACTIVE_LOW)
            for zid, z in self._zones.items()
        }
        # MQ-2 via ADC MCP3008 sur SPI0 / CE0
        self._mq2 = {zid: MCP3008(channel=z["mq2_channel"]) for zid, z in self._zones.items()}

        # DS18B20 sur le bus 1-Wire (GPIO4 par défaut, dtoverlay=w1-gpio)
        self._ds_paths = self._map_ds18b20()

        # DHT22 (lecture lente : au plus toutes les 2 s, résultat mis en cache)
        self._dht = None
        self._dht_cache: Tuple[Optional[float], Optional[float]] = (None, None)
        self._dht_last = 0.0
        try:
            import adafruit_dht
            import board
            self._dht = adafruit_dht.DHT22(getattr(board, f"D{config.DHT22_PIN}"), use_pulseio=False)
        except Exception as exc:  # bibliothèque absente ou broche invalide
            log.warning("DHT22 indisponible : %s", exc)

        # Actionneurs
        self._leds = {zid: LED(z["led_pin"]) for zid, z in self._zones.items()}
        self._status_led = LED(config.STATUS_LED_PIN)
        self._buzzer = Buzzer(config.BUZZER_PIN)
        self._buzz_pattern = None
        self._led_modes: Dict[str, str] = {}

        # LCD 16x2 I2C (PCF8574)
        self._lcd = None
        self._lcd_lock = threading.Lock()
        try:
            from RPLCD.i2c import CharLCD
            self._lcd = CharLCD("PCF8574", config.LCD_I2C_ADDRESS,
                                cols=config.LCD_COLS, rows=config.LCD_ROWS, charmap="A00")
            self._lcd.clear()
        except Exception as exc:
            log.error("LCD I2C introuvable à 0x%02X : %s", config.LCD_I2C_ADDRESS, exc)

        # Boutons
        self._btn_ack = _DualButton(config.BTN_ACK_PIN, hold_time=3.0)
        self._btn_mode = _DualButton(config.BTN_MODE_PIN)
        self._btn_next = _DualButton(config.BTN_NEXT_PIN)

    # ------------------------------------------------------------------ 1-Wire
    def _map_ds18b20(self) -> Dict[str, Optional[str]]:
        """Associe chaque zone à un fichier w1_slave (adresse explicite ou ordre trié)."""
        found = sorted(p.split("/")[-1] for p in glob.glob(f"{W1_ROOT}/28-*"))
        log.info("DS18B20 détectés : %s", found or "aucun")
        mapping, free = {}, [f for f in found
                             if f not in {z["ds18b20_id"] for z in self._zones.values()}]
        for zid, z in self._zones.items():
            dev = z["ds18b20_id"] or (free.pop(0) if free else None)
            mapping[zid] = f"{W1_ROOT}/{dev}/w1_slave" if dev else None
        return mapping

    # ---------------------------------------------------------------- Capteurs
    def read_flame(self, zone_id: str) -> bool:
        return bool(self._flame[zone_id].value)

    def read_smoke_raw(self, zone_id: str) -> float:
        return float(self._mq2[zone_id].value)

    def read_zone_temp(self, zone_id: str) -> Optional[float]:
        path = self._ds_paths.get(zone_id)
        if not path:
            return None
        try:
            with open(path) as f:
                lines = f.read().splitlines()
            if not lines or not lines[0].endswith("YES"):  # CRC invalide
                return None
            return int(lines[1].split("t=")[1]) / 1000.0
        except (OSError, IndexError, ValueError):
            return None

    def read_ambient(self):
        if self._dht is None:
            return (None, None)
        now = time.monotonic()
        if now - self._dht_last >= 2.0:
            self._dht_last = now
            try:
                t, h = self._dht.temperature, self._dht.humidity
                if t is not None and h is not None:
                    self._dht_cache = (float(t), float(h))
                else:
                    self._dht_cache = (None, None)
            except RuntimeError:  # erreurs de timing fréquentes avec le DHT22
                self._dht_cache = (None, None)
        return self._dht_cache

    # ------------------------------------------------------------- Actionneurs
    def set_zone_led(self, zone_id, mode):
        if self._led_modes.get(zone_id) != mode:  # évite de relancer le clignotement
            self._led_modes[zone_id] = mode
            _apply_led(self._leds[zone_id], mode)

    def set_status_led(self, mode):
        if self._led_modes.get("_status") != mode:
            self._led_modes["_status"] = mode
            _apply_led(self._status_led, mode)

    def set_buzzer(self, pattern):
        if pattern == self._buzz_pattern:
            return
        self._buzz_pattern = pattern
        if pattern == BUZZ_ALARM:
            self._buzzer.beep(on_time=0.3, off_time=0.2)
        elif pattern == BUZZ_WARN:
            self._buzzer.beep(on_time=0.1, off_time=4.9)
        else:
            self._buzzer.off()

    # --------------------------------------------------------------------- IHM
    def lcd_write(self, line1, line2):
        if self._lcd is None:
            return
        with self._lcd_lock:
            try:
                self._lcd.cursor_pos = (0, 0)
                self._lcd.write_string(line1[:config.LCD_COLS].ljust(config.LCD_COLS))
                self._lcd.cursor_pos = (1, 0)
                self._lcd.write_string(line2[:config.LCD_COLS].ljust(config.LCD_COLS))
            except OSError as exc:  # bus I2C perturbé : on réessaiera au prochain cycle
                log.warning("Écriture LCD échouée : %s", exc)

    def bind_buttons(self, handlers):
        self._btn_ack.on_short = handlers.get("ack")
        self._btn_ack.on_long = handlers.get("ack_long")
        self._btn_mode.on_short = handlers.get("mode")
        self._btn_next.on_short = handlers.get("next")
        self._btn_next.on_long = handlers.get("next_long")

    def close(self):
        self.set_buzzer("off")
        for led in list(self._leds.values()) + [self._status_led]:
            led.off()
        if self._lcd:
            try:
                self._lcd.clear()
                self._lcd.write_string("FireWatch arrete")
            except OSError:
                pass
        if self._dht:
            self._dht.exit()
