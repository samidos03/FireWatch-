"""
Appel vocal automatique au 15 (Protection Civile) via un module GSM en UART.

Commandes AT utilisées (SIM800L ; identiques sur SIM7600) :
  AT / ATE0          test de communication, désactive l'écho
  AT+CSQ             qualité du signal (0..31)
  AT+CMIC=0,10       gain du micro (entrée audio venant de la carte son)
  ATD<numero>;       appel vocal
  AT+CLCC            état de l'appel (2 = numérotation, 3 = sonnerie, 0 = décroché)
  ATH                raccrocher

Déroulé d'un appel :
  1. la voix IA génère le message (voice.py)     <- avant de composer
  2. ATD15;  puis attente du décroché (AT+CLCC)
  3. lecture du message VOICE_REPEAT fois dans le micro du GSM
  4. ATH ; nouvelle tentative si pas de réponse / occupé (CALL_RETRIES)

Tout se passe dans un thread dédié : la surveillance des zones continue
pendant l'appel.
"""
import logging
import os
import queue
import threading
import time
from typing import List, Optional

from . import config
from .voice import VoiceSynth, build_message

log = logging.getLogger(__name__)

ANSWERED, NO_ANSWER, BUSY, ERROR = "DECROCHE", "PAS DE REPONSE", "OCCUPE", "ERREUR"


class GsmModem:
    """Pilote AT minimal. En simulation, l'appel est simulé (décroché après 3 s)."""

    def __init__(self, simulation: bool):
        self.simulation = simulation
        self.ser = None
        self.ready = simulation
        self.signal: Optional[int] = 20 if simulation else None
        if simulation or not config.GSM_ENABLED:
            return
        try:
            import serial
            self.ser = serial.Serial(config.GSM_PORT, config.GSM_BAUD, timeout=0.5)
            self.ready = self._init_modem()
        except Exception as exc:
            log.error("Module GSM indisponible sur %s : %s", config.GSM_PORT, exc)

    # ------------------------------------------------------------------ bas niveau
    def _cmd(self, command: str, expect: str = "OK", timeout: float = 3.0) -> str:
        self.ser.reset_input_buffer()
        self.ser.write((command + "\r").encode())
        deadline, buf = time.monotonic() + timeout, ""
        while time.monotonic() < deadline:
            buf += self.ser.read(self.ser.in_waiting or 1).decode(errors="ignore")
            if expect in buf or "ERROR" in buf:
                break
        return buf

    def _init_modem(self) -> bool:
        for _ in range(5):
            if "OK" in self._cmd("AT"):
                self._cmd("ATE0")
                self._cmd("AT+CMIC=0,10")
                self.signal_quality()
                log.info("Module GSM prêt (signal CSQ=%s)", self.signal)
                return True
            time.sleep(1)
        log.error("Le module GSM ne répond pas aux commandes AT")
        return False

    def signal_quality(self) -> Optional[int]:
        if not self.ser:
            return self.signal
        try:
            self.signal = int(self._cmd("AT+CSQ").split("+CSQ:")[1].split(",")[0])
        except (IndexError, ValueError):
            self.signal = None
        return self.signal

    # ------------------------------------------------------------------ appel
    def dial_and_wait_answer(self, number: str) -> str:
        """Compose le numéro et attend le décroché. Renvoie ANSWERED/NO_ANSWER/BUSY/ERROR."""
        if self.simulation:
            log.warning("[GSM SIMULÉ] Appel vers %s ... décroché", number)
            time.sleep(3)
            return ANSWERED
        if not self.ready:
            return ERROR
        resp = self._cmd(f"ATD{number};", timeout=10)
        if "ERROR" in resp or "NO CARRIER" in resp:
            return ERROR
        deadline = time.monotonic() + config.CALL_ANSWER_TIMEOUT_S
        while time.monotonic() < deadline:
            resp = self._cmd("AT+CLCC", timeout=1.5)
            if "BUSY" in resp:
                return BUSY
            if "NO CARRIER" in resp or "NO ANSWER" in resp:
                return NO_ANSWER
            # +CLCC: <id>,<dir>,<stat>,<mode>,... ; stat 0 = appel actif (décroché)
            for line in resp.splitlines():
                if line.startswith("+CLCC:"):
                    fields = line.split(":")[1].split(",")
                    if len(fields) > 3 and fields[2].strip() == "0" and fields[3].strip() == "0":
                        return ANSWERED
            time.sleep(1)
        self.hang_up()
        return NO_ANSWER

    def hang_up(self) -> None:
        if self.ser:
            self._cmd("ATH")


class EmergencyCaller:
    """File des appels d'urgence, traitée en arrière-plan avec nouvelles tentatives."""

    def __init__(self, simulation: bool, on_result=None):
        self.modem = GsmModem(simulation)
        self.voice = VoiceSynth(simulation)
        self.on_result = on_result         # callback(message) -> journal
        self.in_call = False
        self.last_status: Optional[str] = None
        self.last_message: Optional[str] = None
        self.call_log: List[str] = []
        self._q: "queue.Queue[str]" = queue.Queue()
        self._wav = os.path.join(config.DATA_DIR, "alerte_15.wav")
        threading.Thread(target=self._worker, daemon=True, name="emergency-call").start()

    def request_call(self, zones, ambient_t, humidity) -> str:
        """Prépare le texte immédiatement (photo de la situation) puis met l'appel en file."""
        text = build_message(zones, ambient_t, humidity)
        self._q.put(text)
        return text

    def _report(self, msg: str) -> None:
        self.call_log.append(f"{time.strftime('%H:%M:%S')} {msg}")
        self.call_log = self.call_log[-20:]
        log.warning(msg)
        if self.on_result:
            self.on_result(msg)

    def _worker(self):
        while True:
            text = self._q.get()
            self.in_call = True
            self.last_message = text
            try:
                wav = self.voice.synthesize(text, self._wav)
                if wav is None:
                    self._report("Voix IA indisponible : appel passé, message non lu (voir data/alerte_15.txt)")
                number = config.EMERGENCY_NUMBER
                for attempt in range(1, config.CALL_RETRIES + 1):
                    self._report(f"Appel {number} (tentative {attempt}/{config.CALL_RETRIES})")
                    status = self.modem.dial_and_wait_answer(number)
                    self.last_status = status
                    if status == ANSWERED:
                        time.sleep(1.0)
                        for _ in range(config.VOICE_REPEAT if wav else 0):
                            self.voice.play(wav)
                            time.sleep(0.8)
                        self.modem.hang_up()
                        self._report(f"Appel {number} : {status}, message vocal diffusé "
                                     f"{config.VOICE_REPEAT if wav else 0} fois")
                        break
                    self._report(f"Appel {number} : {status}")
                    time.sleep(config.CALL_RETRY_DELAY_S)
                else:
                    self._report(f"ÉCHEC : le {number} n'a pas pu être joint après {config.CALL_RETRIES} essais")
            except Exception as exc:
                self._report(f"Erreur pendant l'appel : {exc}")
            finally:
                self.in_call = False
