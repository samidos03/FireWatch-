"""
Inférence du modèle IA de classification du risque d'incendie (sur la carte).

Entrées (par zone) : fumée %, pente fumée %/s, flamme 0/1, température °C, humidité %
Sortie : 0 = normal, 1 = pré-alerte, 2 = feu, avec la probabilité associée.
"""
import logging
import os
import time
from typing import Optional, Tuple

from .. import config

log = logging.getLogger(__name__)

FEATURES = ["smoke_pct", "smoke_slope", "flame", "temp", "humidity"]


class FireRiskModel:
    def __init__(self, path: str = config.AI_MODEL_PATH):
        self.model = None
        self.last_latency_ms = 0.0
        self.mean_latency_ms = 0.0
        self._n = 0
        if not config.AI_ENABLED:
            return
        if not os.path.exists(path):
            log.warning("Modèle IA absent (%s) : lancez `python -m firewatch.ai.train`", path)
            return
        try:
            import joblib
            self.model = joblib.load(path)
            log.info("Modèle IA chargé : %s", path)
        except Exception as exc:
            log.error("Chargement du modèle IA impossible : %s", exc)

    @property
    def available(self) -> bool:
        return self.model is not None

    def predict(self, smoke_pct: Optional[float], slope: float, flame: bool,
                temp: Optional[float], humidity: Optional[float]) -> Tuple[Optional[int], float]:
        if self.model is None or smoke_pct is None or temp is None:
            return None, 0.0
        x = [[smoke_pct, slope, 1.0 if flame else 0.0, temp, humidity if humidity is not None else 40.0]]
        t0 = time.perf_counter()
        proba = self.model.predict_proba(x)[0]
        self.last_latency_ms = (time.perf_counter() - t0) * 1000
        self._n += 1
        self.mean_latency_ms += (self.last_latency_ms - self.mean_latency_ms) / self._n
        level = int(self.model.classes_[proba.argmax()])
        return level, float(proba.max())
