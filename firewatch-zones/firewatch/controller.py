"""
Contrôleur principal : acquisition -> décision -> signalisation -> appel au 15.

    +-----------+    +-----------+    +-------------+    +-------------------+
    | Capteurs  | -> | Mise en   | -> | Machines à  | -> | LEDs, buzzer, LCD |
    | 4 zones   |    | forme +IA |    | états/zone  |    | journal, appel 15 |
    +-----------+    +-----------+    +-------------+    +-------------------+

Modes :
  AUTO   : l'appel au 15 part seul EMERGENCY_DELAY_S après un FEU confirmé
           (sauf fausse alarme déclarée), ou tout de suite si >= 2 zones brûlent.
  MANUEL : pas d'appel automatique ; l'opérateur appelle (appui long NEXT / web).

Les boutons et le tableau de bord web appellent les méthodes publiques,
protégées par un verrou (ils s'exécutent dans d'autres threads).
"""
import logging
import threading
import time
from collections import deque
from typing import Optional

from . import config
from .ai.model import FireRiskModel
from .gsm import EmergencyCaller
from .hardware.base import BUZZ_ALARM, BUZZ_OFF, BUZZ_WARN, LED_FAST, LED_OFF, LED_ON, LED_SLOW
from .notifier import TelegramNotifier
from .storage import Storage
from .zone import FIRE, NORMAL, STATE_NAMES, WARNING, Reading, Zone, is_high_risk

log = logging.getLogger(__name__)

AUTO, MANUAL = "AUTO", "MANUEL"
LCD_STATE = {NORMAL: "OK", WARNING: "AL", FIRE: "FE"}


class Controller:
    def __init__(self, hw, simulation: bool, storage: Optional[Storage] = None,
                 caller: Optional[EmergencyCaller] = None):
        self.hw = hw
        self.simulation = simulation
        self.lock = threading.RLock()
        self.storage = storage or Storage()
        self.model = FireRiskModel()
        self.notifier = TelegramNotifier()
        self.caller = caller or EmergencyCaller(
            simulation, on_result=lambda m: self.storage.log_event(None, "APPEL_15", m))

        self.zones = [Zone(z["id"], z["name"], z.get("spoken", z["name"])) for z in config.ZONES]
        self.baseline = {z.id: 0.1 for z in self.zones}
        self._smoke_hist = {z.id: deque(maxlen=10) for z in self.zones}
        self.ambient = (None, None)
        self._dht_failures = 0
        self.dht_fault = False

        self.mode = AUTO
        self.lcd_page = 0

        # Appel d'urgence
        self.call_made_at: Optional[float] = None
        self.called_zones = set()
        self.call_countdown: Optional[int] = None

        self.running = False
        self._last_log = 0.0
        self.started_at = time.time()

        hw.bind_buttons({
            "ack": self.acknowledge,
            "ack_long": self.declare_false_alarm,
            "mode": self.toggle_mode,
            "next": self.next_page,
            "next_long": self.manual_call,
        })

    # ======================================================================
    # Démarrage
    # ======================================================================
    def calibrate(self) -> None:
        """Ligne de base des MQ-2 (air propre) : moyenne sur CALIBRATION_SECONDS."""
        self.hw.set_status_led(LED_SLOW)
        samples = {z.id: [] for z in self.zones}
        end = time.monotonic() + config.CALIBRATION_SECONDS
        while time.monotonic() < end:
            remaining = int(end - time.monotonic())
            self.hw.lcd_write("FireWatch Zones", f"Calibration {remaining:2d}s")
            for z in self.zones:
                v = self.hw.read_smoke_raw(z.id)
                if 0.01 < v < 0.99:
                    samples[z.id].append(v)
            time.sleep(0.5)
        for z in self.zones:
            if samples[z.id]:
                self.baseline[z.id] = max(0.02, sum(samples[z.id]) / len(samples[z.id]))
        msg = "Calibration MQ-2 : " + ", ".join(f"{k}={v:.3f}" for k, v in self.baseline.items())
        log.info(msg)
        self.storage.log_event(None, "SYSTEM", msg)

    # ======================================================================
    # Boucle principale
    # ======================================================================
    def run(self) -> None:
        self.running = True
        self.storage.log_event(None, "SYSTEM",
                               f"Démarrage ({'simulation' if self.simulation else 'Raspberry Pi'})")
        next_tick = time.monotonic()
        while self.running:
            try:
                self.step()
            except Exception:  # une erreur ponctuelle ne doit pas arrêter la surveillance
                log.exception("Erreur dans la boucle de contrôle")
            next_tick += config.LOOP_PERIOD_S
            time.sleep(max(0.0, next_tick - time.monotonic()))

    def stop(self) -> None:
        self.running = False

    def step(self, now: Optional[float] = None) -> None:
        now = time.monotonic() if now is None else now
        with self.lock:
            self._read_ambient()
            amb_t, hum = self.ambient
            for z in self.zones:
                reading = self._acquire(z, now, amb_t, hum)
                for ev in z.update(reading, now):
                    self._handle_event(z, ev)
            self._emergency_logic(now)
            self._apply_signals()
            self._update_lcd()
            if now - self._last_log >= config.LOG_PERIOD_S:
                self._last_log = now
                for z in self.zones:
                    if z.last:
                        self.storage.log_measurement(z.id, z.last, z.state)

    # ----------------------------------------------------------------------
    def _read_ambient(self) -> None:
        t, h = self.hw.read_ambient()
        if t is None:
            self._dht_failures += 1
            if self._dht_failures == config.SENSOR_FAULT_LIMIT * 3:  # DHT lent : tolérance plus large
                self.dht_fault = True
                self.storage.log_event(None, "FAULT", "Défaut capteur DHT22")
        else:
            if self.dht_fault:
                self.storage.log_event(None, "FAULT_CLEARED", "DHT22 rétabli")
            self._dht_failures, self.dht_fault = 0, False
            self.ambient = (t, h)  # sinon on garde la dernière valeur valide

    def _acquire(self, z: Zone, now: float, amb_t, hum) -> Reading:
        raw = self.hw.read_smoke_raw(z.id)
        valid = 0.01 < raw < 0.99          # 0 V ou saturation = fil coupé / capteur HS
        z.report_sensor(valid)
        smoke, slope = None, 0.0
        if valid:
            base = self.baseline[z.id]
            smoke = round(max(0.0, (raw - base) / (1.0 - base) * 100.0), 1)
            hist = self._smoke_hist[z.id]
            hist.append((now, smoke))
            if len(hist) >= 3 and hist[-1][0] > hist[0][0]:
                slope = round((hist[-1][1] - hist[0][1]) / (hist[-1][0] - hist[0][0]), 2)
        temp = self.hw.read_zone_temp(z.id)
        if temp is None:
            temp = amb_t                    # repli sur la température ambiante
        flame = self.hw.read_flame(z.id)
        ai_level, ai_conf = self.model.predict(smoke, slope, flame, temp, hum)
        return Reading(flame, smoke, slope, temp, hum, amb_t, ai_level, round(ai_conf, 2))

    # ----------------------------------------------------------------------
    def _handle_event(self, z: Zone, ev) -> None:
        log.info("[%s] %s", ev.zone_id, ev.message)
        self.storage.log_event(ev.zone_id, ev.kind, ev.message)
        if ev.kind == "STATE" and ev.new is not None and ev.new > ev.old:
            if ev.new == FIRE:
                self.lcd_page = 0
            r = z.last
            details = ""
            if r:
                details = (f"\nFumée {r.smoke_pct}% | T {r.temp}°C | flamme {'oui' if r.flame else 'non'}"
                           f" | IA {r.ai_level} ({r.ai_conf:.0%})")
            icon = "🔥" if ev.new == FIRE else "⚠️"
            self.notifier.notify((z.id, ev.new), f"{icon} {z.name} : {STATE_NAMES[ev.new]}{details}")
        elif ev.kind == "FAULT":
            self.notifier.notify((z.id, "fault"), f"🛠 {z.name} : {ev.message}")

    # ----------------------------------------------------------------------
    def _emergency_logic(self, now: float) -> None:
        """Décide quand appeler le 15."""
        fire_zones = [z for z in self.zones if z.state == FIRE]
        if not fire_zones:
            if self.call_made_at is not None:
                self.storage.log_event(None, "EMERGENCY", "Plus aucune zone en feu")
            self.call_made_at, self.called_zones, self.call_countdown = None, set(), None
            return

        if self.call_made_at is None:
            if self.mode != AUTO:
                self.call_countdown = None  # MANUEL : l'opérateur décide
                return
            elapsed = now - min(z.fire_since for z in fire_zones)
            multi = len(fire_zones) >= config.EMERGENCY_MULTI_ZONE
            self.call_countdown = max(0, int(config.EMERGENCY_DELAY_S - elapsed))
            if elapsed >= config.EMERGENCY_DELAY_S or multi:
                self._call_15(fire_zones, now, "plusieurs zones en feu" if multi else "délai écoulé")
        else:
            self.call_countdown = None
            if any(z.id not in self.called_zones for z in fire_zones):
                self._call_15(fire_zones, now, "propagation à une nouvelle zone")
            elif now - self.call_made_at >= config.EMERGENCY_REPEAT_S:
                self._call_15(fire_zones, now, "feu persistant")

    def _call_15(self, fire_zones, now, reason) -> None:
        amb_t, hum = self.ambient
        text = self.caller.request_call(fire_zones, amb_t, hum)
        self.call_made_at = now
        self.called_zones = {z.id for z in fire_zones}
        self.storage.log_event(None, "EMERGENCY", f"Appel {config.EMERGENCY_NUMBER} demandé ({reason})")
        self.notifier.notify(("call", now), f"📞 Appel {config.EMERGENCY_NUMBER} ({reason})\n{text}")

    # ----------------------------------------------------------------------
    def _apply_signals(self) -> None:
        for z in self.zones:
            if z.state == FIRE:
                mode = LED_FAST
            elif z.state == WARNING:
                mode = LED_SLOW
            else:
                mode = LED_ON if z.fault else LED_OFF
            self.hw.set_zone_led(z.id, mode)

        unacked = [z for z in self.zones if z.state > NORMAL and not z.acknowledged]
        if any(z.state == FIRE for z in unacked):
            self.hw.set_buzzer(BUZZ_ALARM)
        elif unacked:
            self.hw.set_buzzer(BUZZ_WARN)
        else:
            self.hw.set_buzzer(BUZZ_OFF)

        any_fault = self.dht_fault or any(z.fault for z in self.zones)
        self.hw.set_status_led(LED_SLOW if any_fault else LED_ON)

    # ----------------------------------------------------------------------
    def _update_lcd(self) -> None:
        amb_t, hum = self.ambient
        if self.lcd_page == 0:
            line1 = " ".join(f"{z.id}{LCD_STATE[z.state]}" for z in self.zones)  # "AOK BOK CFE DOK"
            if self.caller.in_call:
                line2 = f"APPEL {config.EMERGENCY_NUMBER[-9:]}"
            elif self.call_countdown is not None:
                line2 = f"Appel 15 dans{self.call_countdown:3d}"
            elif self.call_made_at is not None:
                line2 = f"15: {self.caller.last_status or 'en cours'}"
            else:
                t = f"{amb_t:.0f}C" if amb_t is not None else "--C"
                h = f"{hum:.0f}%" if hum is not None else "--%"
                risk = "R+" if is_high_risk(amb_t, hum) else ""
                line2 = f"{'AUTO' if self.mode == AUTO else 'MAN '} {t} {h} {risk}"
        else:
            z = self.zones[self.lcd_page - 1]
            r = z.last
            line1 = f"{z.id} DEFAUT MQ-2" if z.fault else \
                f"{z.id} {STATE_NAMES[z.state]:<7}{'ACK' if z.acknowledged else ''}"
            if r:
                s = f"{r.smoke_pct:.0f}" if r.smoke_pct is not None else "--"
                t = f"{r.temp:.0f}" if r.temp is not None else "--"
                line2 = f"F{int(r.flame)} S{s}% T{t} I{r.ai_level if r.ai_level is not None else '-'}"
            else:
                line2 = "..."
        self.hw.lcd_write(line1, line2)

    # ======================================================================
    # Commandes opérateur (boutons + web)
    # ======================================================================
    def acknowledge(self, zone_id: Optional[str] = None) -> None:
        with self.lock:
            for z in self.zones:
                if zone_id in (None, z.id):
                    ev = z.acknowledge()
                    if ev:
                        self._handle_event(z, ev)

    def declare_false_alarm(self, zone_id: Optional[str] = None) -> None:
        """L'opérateur a vérifié sur place / caméra : pas de feu. Annule l'appel en attente."""
        with self.lock:
            for z in self.zones:
                if zone_id in (None, z.id):
                    ev = z.declare_false_alarm()
                    if ev:
                        self._handle_event(z, ev)
            if not any(z.state == FIRE for z in self.zones):
                self.call_countdown = None

    def manual_call(self) -> bool:
        """Appel du 15 décidé par l'opérateur (zones en FEU, sinon en ALERTE)."""
        with self.lock:
            zones = [z for z in self.zones if z.state == FIRE] or \
                    [z for z in self.zones if z.state == WARNING]
            if not zones:
                self.storage.log_event(None, "EMERGENCY", "Appel manuel refusé : aucune zone en alerte")
                return False
            self._call_15(zones, time.monotonic(), "décision de l'opérateur")
            return True

    def toggle_mode(self) -> None:
        with self.lock:
            self.mode = MANUAL if self.mode == AUTO else AUTO
            self.storage.log_event(None, "MODE", f"Mode {self.mode}")

    def next_page(self) -> None:
        with self.lock:
            self.lcd_page = (self.lcd_page + 1) % (len(self.zones) + 1)

    # ======================================================================
    def status(self) -> dict:
        with self.lock:
            amb_t, hum = self.ambient
            zones = []
            for z in self.zones:
                r = z.last
                zones.append({
                    "id": z.id, "name": z.name, "state": z.state, "state_name": STATE_NAMES[z.state],
                    "acknowledged": z.acknowledged, "fault": z.fault,
                    "flame": r.flame if r else None, "smoke": r.smoke_pct if r else None,
                    "slope": r.smoke_slope if r else None, "temp": r.temp if r else None,
                    "ai_level": r.ai_level if r else None, "ai_conf": r.ai_conf if r else None,
                    "gps": config.ZONE_GPS.get(z.id),
                })
            return {
                "mode": self.mode, "simulation": self.simulation,
                "ambient_temp": amb_t, "humidity": hum, "high_risk": is_high_risk(amb_t, hum),
                "dht_fault": self.dht_fault, "zones": zones,
                "emergency": {
                    "number": config.EMERGENCY_NUMBER,
                    "countdown": self.call_countdown,
                    "called": self.call_made_at is not None,
                    "in_call": self.caller.in_call,
                    "last_status": self.caller.last_status,
                    "last_message": self.caller.last_message,
                    "voice_engine": self.caller.voice.engine,
                    "voice_latency_ms": self.caller.voice.last_latency_ms,
                    "gsm_ready": self.caller.modem.ready, "gsm_signal": self.caller.modem.signal,
                    "log": self.caller.call_log[-6:],
                },
                "ai": {"available": self.model.available,
                       "latency_ms": round(self.model.mean_latency_ms, 3)},
                "uptime_s": int(time.time() - self.started_at),
            }
