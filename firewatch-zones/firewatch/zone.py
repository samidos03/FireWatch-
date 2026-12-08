"""
Machine à états d'une zone de forêt.

États : NORMAL -> WARNING (pré-alerte) -> FIRE (feu confirmé)

Décision en 3 étages :
  1. Règles à seuils AVEC hystérésis (seuils abaissés si l'air est chaud et sec)
  2. Fusion avec l'IA : l'IA peut avancer une pré-alerte, ou confirmer un feu
     quand les règles voient déjà au moins une pré-alerte
  3. Anti-rebond temporel : CONFIRM_SAMPLES mesures consécutives pour monter,
     CLEAR_SECONDS de calme pour redescendre

Ce module ne touche à aucun matériel : il est entièrement testable (tests/).
"""
import time
from dataclasses import dataclass, field
from typing import List, Optional

from . import config

NORMAL, WARNING, FIRE = 0, 1, 2
STATE_NAMES = {NORMAL: "NORMAL", WARNING: "ALERTE", FIRE: "FEU"}


@dataclass
class Reading:
    """Mesures d'une zone à un instant donné."""
    flame: bool
    smoke_pct: Optional[float]      # None si le MQ-2 est en défaut
    smoke_slope: float              # %/s
    temp: Optional[float]           # température zone (ou ambiante en repli)
    humidity: Optional[float]       # humidité ambiante
    ambient_temp: Optional[float]
    ai_level: Optional[int] = None  # prédiction IA (0/1/2) ou None
    ai_conf: float = 0.0


@dataclass
class Event:
    zone_id: str
    kind: str        # STATE, ACK, FALSE_ALARM, FAULT, FAULT_CLEARED
    message: str
    old: Optional[int] = None
    new: Optional[int] = None


def is_high_risk(ambient_temp: Optional[float], humidity: Optional[float]) -> bool:
    """Risque météo élevé : air chaud ET sec (favorable à la propagation)."""
    return (ambient_temp is not None and humidity is not None
            and ambient_temp >= config.HOT_TEMPERATURE and humidity <= config.DRY_HUMIDITY)


def rule_level(r: Reading, current: int, high_risk: bool) -> int:
    """Niveau proposé par les règles, avec hystérésis selon l'état courant."""
    f = config.HIGH_RISK_FACTOR if high_risk else 1.0
    smoke = r.smoke_pct if r.smoke_pct is not None else 0.0
    temp = r.temp if r.temp is not None else 0.0

    # --- FEU ---------------------------------------------------------------
    if current == FIRE:
        # On reste en FEU tant qu'un indice fort subsiste (seuils "OFF" plus bas)
        if r.flame or smoke >= config.SMOKE_FIRE_OFF * f or temp >= config.TEMP_WARN_ON:
            return FIRE
    else:
        fire = (
            # flamme seule = possible reflet solaire -> il faut un 2e indice
            (r.flame and (smoke >= config.SMOKE_WARN_ON * f or temp >= config.TEMP_WARN_ON))
            or (smoke >= config.SMOKE_FIRE_ON * f and temp >= config.TEMP_WARN_ON)
            or (temp >= config.TEMP_FIRE_ON and smoke >= config.SMOKE_WARN_ON * f)
            # MQ-2 en défaut : flamme + chaleur suffisent
            or (r.smoke_pct is None and r.flame and temp >= config.TEMP_WARN_ON)
        )
        if fire:
            return FIRE

    # --- PRÉ-ALERTE ----------------------------------------------------------
    if current >= WARNING:
        if (r.flame or smoke >= config.SMOKE_WARN_OFF * f
                or temp >= config.TEMP_WARN_ON - 5 or r.smoke_slope >= config.SMOKE_SLOPE_WARN):
            return WARNING
    elif (r.flame or smoke >= config.SMOKE_WARN_ON * f
          or temp >= config.TEMP_WARN_ON or r.smoke_slope >= config.SMOKE_SLOPE_WARN):
        return WARNING
    return NORMAL


def fuse_with_ai(rule: int, r: Reading) -> int:
    """Combine la décision des règles et celle du modèle IA."""
    if r.ai_level is None or r.ai_conf < config.AI_CONFIDENCE:
        return rule
    if r.ai_level == FIRE and rule >= WARNING:
        return FIRE                # l'IA confirme le feu plus tôt que les seuils
    if r.ai_level >= WARNING:
        return max(rule, WARNING)  # l'IA peut lever une pré-alerte précoce
    return rule                    # l'IA ne fait jamais baisser le niveau (sécurité)


@dataclass
class Zone:
    id: str
    name: str
    spoken: str = ""        # nom prononcé par la voix IA
    state: int = NORMAL
    acknowledged: bool = False
    fault: bool = False
    fire_since: Optional[float] = None
    last: Optional[Reading] = None
    target: int = NORMAL
    _up_count: int = 0
    _calm_since: Optional[float] = None
    _fault_count: int = 0
    events: List[Event] = field(default_factory=list)

    # ------------------------------------------------------------------ défauts
    def report_sensor(self, ok: bool) -> None:
        """Compte les lectures MQ-2 invalides ; déclare / lève un défaut."""
        if ok:
            self._fault_count = 0
            if self.fault:
                self.fault = False
                self.events.append(Event(self.id, "FAULT_CLEARED", "Capteur fumée rétabli"))
        else:
            self._fault_count += 1
            if not self.fault and self._fault_count >= config.SENSOR_FAULT_LIMIT:
                self.fault = True
                self.events.append(Event(self.id, "FAULT", "Défaut capteur fumée (MQ-2)"))

    # ------------------------------------------------------------------ mise à jour
    def update(self, r: Reading, now: Optional[float] = None) -> List[Event]:
        """Intègre une nouvelle mesure et renvoie les événements générés."""
        now = time.monotonic() if now is None else now
        self.last = r
        high_risk = is_high_risk(r.ambient_temp, r.humidity)
        self.target = fuse_with_ai(rule_level(r, self.state, high_risk), r)

        if self.target > self.state:
            self._calm_since = None
            self._up_count += 1
            if self._up_count >= config.CONFIRM_SAMPLES:
                self._set_state(self.target, now, "confirmé (%d mesures)" % self._up_count)
        elif self.target < self.state:
            self._up_count = 0
            if self._calm_since is None:
                self._calm_since = now
            elif now - self._calm_since >= config.CLEAR_SECONDS:
                self._set_state(self.target, now, "retour au calme")
        else:
            self._up_count = 0
            self._calm_since = None

        out, self.events = self.events, []
        return out

    def _set_state(self, new: int, now: float, why: str) -> None:
        old, self.state = self.state, new
        self._up_count, self._calm_since = 0, None
        if new > old:
            self.acknowledged = False  # une aggravation réarme le buzzer
        if new == FIRE:
            self.fire_since = now
        elif old == FIRE:
            self.fire_since = None
        self.events.append(Event(self.id, "STATE",
                                 f"{STATE_NAMES[old]} -> {STATE_NAMES[new]} ({why})", old, new))

    # ------------------------------------------------------------------ opérateur
    def acknowledge(self) -> Optional[Event]:
        if self.state > NORMAL and not self.acknowledged:
            self.acknowledged = True
            return Event(self.id, "ACK", f"Alarme {STATE_NAMES[self.state]} acquittée")
        return None

    def declare_false_alarm(self) -> Optional[Event]:
        """L'opérateur a vérifié : pas de feu. Remise à zéro (re-détection possible)."""
        if self.state == NORMAL:
            return None
        old = self.state
        self.state, self.fire_since, self.acknowledged = NORMAL, None, False
        self._up_count, self._calm_since = 0, None
        return Event(self.id, "FALSE_ALARM", f"Fausse alarme déclarée ({STATE_NAMES[old]})", old, NORMAL)
