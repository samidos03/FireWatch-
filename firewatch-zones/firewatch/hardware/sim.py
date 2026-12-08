"""
Matériel simulé : permet de faire tourner tout le système sur un PC.

Chaque zone suit un scénario ('normal', 'smoke', 'fire', 'hot') déclenché
depuis le tableau de bord web. Les grandeurs évoluent progressivement vers
leur cible (filtre du 1er ordre + bruit) pour que les pentes soient réalistes.
"""
import random
import threading
import time
from typing import Callable, Dict, Optional

from .. import config
from .base import BUZZ_OFF, LED_OFF, Hardware

# Cibles (fumée normalisée 0..1, température °C, flamme) par scénario
SCENARIOS = {
    "normal": {"smoke": 0.12, "temp": 24.0, "flame": False},
    "smoke": {"smoke": 0.38, "temp": 27.0, "flame": False},  # fumée sans feu (poussière, brûlage lointain)
    "hot": {"smoke": 0.14, "temp": 48.0, "flame": False},    # forte chaleur au sol
    "fire": {"smoke": 0.80, "temp": 75.0, "flame": True},    # feu déclaré
}


class SimWorld:
    def __init__(self):
        self.lock = threading.Lock()
        self.scenario = {z["id"]: "normal" for z in config.ZONES}
        self.smoke = {z["id"]: 0.12 for z in config.ZONES}
        self.temp = {z["id"]: 24.0 for z in config.ZONES}
        self.ambient = [26.0, 45.0]
        self.dry_weather = False
        self.sensor_fault = {z["id"]: False for z in config.ZONES}
        self._last = time.monotonic()

    def set_scenario(self, zone_id: str, scenario: str) -> None:
        if scenario == "fault":
            with self.lock:
                self.sensor_fault[zone_id] = not self.sensor_fault[zone_id]
            return
        if scenario not in SCENARIOS:
            raise ValueError(f"scénario inconnu : {scenario}")
        with self.lock:
            self.scenario[zone_id] = scenario

    def set_dry_weather(self, dry: bool) -> None:
        with self.lock:
            self.dry_weather = dry

    def step(self) -> None:
        """Fait évoluer les grandeurs simulées vers leur cible."""
        with self.lock:
            now = time.monotonic()
            dt, self._last = now - self._last, now
            k = min(1.0, dt / 6.0)  # constante de temps ~6 s
            for zid, scen in self.scenario.items():
                tgt = SCENARIOS[scen]
                self.smoke[zid] += (tgt["smoke"] - self.smoke[zid]) * k
                self.temp[zid] += (tgt["temp"] - self.temp[zid]) * k
            t_tgt, h_tgt = (36.0, 18.0) if self.dry_weather else (26.0, 45.0)
            self.ambient[0] += (t_tgt - self.ambient[0]) * k
            self.ambient[1] += (h_tgt - self.ambient[1]) * k


class SimHardware(Hardware):
    def __init__(self):
        self.world = SimWorld()
        self.handlers: Dict[str, Callable[[], None]] = {}
        # État des actionneurs, lu par le tableau de bord
        self.leds = {z["id"]: LED_OFF for z in config.ZONES}
        self.status_led = LED_OFF
        self.buzzer = BUZZ_OFF
        self.lcd = ["", ""]

    # Capteurs ---------------------------------------------------------------
    def read_flame(self, zone_id):
        self.world.step()
        with self.world.lock:
            return SCENARIOS[self.world.scenario[zone_id]]["flame"] and random.random() > 0.1

    def read_smoke_raw(self, zone_id):
        with self.world.lock:
            if self.world.sensor_fault[zone_id]:
                return 0.0  # fil débranché -> 0 V
            return max(0.0, min(1.0, self.world.smoke[zone_id] + random.gauss(0, 0.005)))

    def read_zone_temp(self, zone_id) -> Optional[float]:
        with self.world.lock:
            return round(self.world.temp[zone_id] + random.gauss(0, 0.2), 2)

    def read_ambient(self):
        with self.world.lock:
            if random.random() < 0.05:  # le DHT22 échoue parfois
                return (None, None)
            return (round(self.world.ambient[0], 1), round(self.world.ambient[1], 1))

    # Actionneurs ------------------------------------------------------------
    def set_zone_led(self, zone_id, mode):
        self.leds[zone_id] = mode

    def set_status_led(self, mode):
        self.status_led = mode

    def set_buzzer(self, pattern):
        self.buzzer = pattern

    # IHM --------------------------------------------------------------------
    def lcd_write(self, line1, line2):
        self.lcd = [line1[:config.LCD_COLS], line2[:config.LCD_COLS]]

    def bind_buttons(self, handlers):
        self.handlers = handlers

    def press(self, name: str) -> None:
        """Appui simulé sur un bouton (depuis le web)."""
        handler = self.handlers.get(name)
        if handler:
            handler()

    def snapshot(self) -> dict:
        return {
            "leds": dict(self.leds), "status_led": self.status_led, "buzzer": self.buzzer,
            "lcd": list(self.lcd),
            "scenarios": dict(self.world.scenario), "dry_weather": self.world.dry_weather,
            "faults": dict(self.world.sensor_fault),
        }
