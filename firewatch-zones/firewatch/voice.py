"""
Voix IA : génération du message d'alerte parlé (synthèse vocale neuronale).

Moteur principal : Piper (réseau de neurones VITS exporté en ONNX), exécuté
hors ligne sur le Raspberry Pi -> aucune dépendance Internet au moment critique.
Secours : espeak-ng (synthèse classique) si Piper n'est pas installé.

La sortie audio (carte son USB) est reliée à l'entrée micro du module GSM :
ce que joue `aplay` est entendu par l'opérateur du 15.
"""
import logging
import os
import shutil
import subprocess
import sys
import time
from typing import Optional

from . import config

log = logging.getLogger(__name__)


def _spell_decimal(value: float, digits: int = 4) -> str:
    """31.6420 -> '31 virgule 6 4 2 0' (dicté chiffre par chiffre, plus clair au téléphone)."""
    whole, frac = f"{abs(value):.{digits}f}".split(".")
    return f"{whole} virgule {' '.join(frac)}"


def build_message(zones, ambient_t: Optional[float], humidity: Optional[float]) -> str:
    """Texte lu à l'opérateur. Court, structuré, répétable."""
    parts = [f"Alerte incendie de forêt. Ceci est un appel automatique du système FireWatch, "
             f"{config.SITE_NAME}."]
    names = ", ".join(z.spoken for z in zones)
    parts.append(f"Feu confirmé dans {'la' if len(zones) == 1 else 'les'} {names}.")
    for z in zones:
        lat, lon = config.ZONE_GPS.get(z.id, (0.0, 0.0))
        parts.append(f"Position {z.spoken} : latitude {_spell_decimal(lat)} "
                     f"{'nord' if lat >= 0 else 'sud'}, longitude {_spell_decimal(lon)} "
                     f"{'est' if lon >= 0 else 'ouest'}.")
        if z.last and z.last.temp is not None:
            parts.append(f"Température mesurée au sol : {z.last.temp:.0f} degrés.")
    if ambient_t is not None and humidity is not None:
        parts.append(f"Météo locale : {ambient_t:.0f} degrés, humidité {humidity:.0f} pour cent.")
    parts.append("Je répète.")
    return " ".join(parts)


class VoiceSynth:
    def __init__(self, simulation: bool):
        self.simulation = simulation
        self.engine = self._detect_engine()
        self.last_latency_ms: Optional[float] = None
        log.info("Moteur de voix : %s", self.engine or "aucun (texte seulement)")

    def _detect_engine(self) -> Optional[str]:
        if shutil.which(config.PIPER_BIN) and os.path.exists(config.PIPER_VOICE):
            return "piper"
        if shutil.which(config.TTS_FALLBACK):
            return "espeak-ng"
        return None

    def synthesize(self, text: str, out_wav: str) -> Optional[str]:
        """Génère le fichier WAV ; renvoie son chemin ou None en cas d'échec."""
        os.makedirs(os.path.dirname(out_wav), exist_ok=True)
        with open(out_wav.replace(".wav", ".txt"), "w", encoding="utf-8") as f:
            f.write(text)  # trace du message (rapport, débogage)
        if self.engine is None:
            return None
        t0 = time.perf_counter()
        try:
            if self.engine == "piper":
                subprocess.run([config.PIPER_BIN, "--model", config.PIPER_VOICE, "--output_file", out_wav],
                               input=text.encode("utf-8"), check=True, timeout=60,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.run([config.TTS_FALLBACK, "-v", "fr", "-s", "140", "-w", out_wav, text],
                               check=True, timeout=60)
        except (subprocess.SubprocessError, OSError) as exc:
            log.error("Synthèse vocale échouée (%s) : %s", self.engine, exc)
            return None
        self.last_latency_ms = (time.perf_counter() - t0) * 1000
        log.info("Message vocal généré en %.0f ms (%s)", self.last_latency_ms, self.engine)
        return out_wav

    def play(self, wav: str) -> None:
        """Joue le WAV (bloquant) vers la carte son reliée au GSM."""
        if self.simulation:
            if sys.platform == "win32":
                import winsound
                winsound.PlaySound(wav, winsound.SND_FILENAME)
            elif shutil.which("aplay"):
                subprocess.run(["aplay", "-q", wav], check=False)
            return
        subprocess.run(["aplay", "-q", "-D", config.AUDIO_DEVICE, wav], check=False, timeout=120)
