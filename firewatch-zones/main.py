"""
Point d'entrée de FireWatch Zones.

    python main.py            # auto : matériel réel sur Raspberry Pi, simulation ailleurs
    python main.py --sim      # force la simulation (PC)
    python main.py --no-web   # sans tableau de bord
"""
import argparse
import logging
import os
import signal
import sys
import threading

from firewatch import config
from firewatch.controller import Controller
from firewatch.hardware import build_hardware
from firewatch.storage import Storage


def main() -> int:
    ap = argparse.ArgumentParser(description="FireWatch Zones - détection d'incendie de forêt par zones")
    ap.add_argument("--sim", action="store_true", help="forcer le mode simulation")
    ap.add_argument("--no-web", action="store_true", help="désactiver le tableau de bord web")
    ap.add_argument("--no-calibration", action="store_true", help="sauter la calibration MQ-2")
    args = ap.parse_args()

    os.makedirs(config.DATA_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(os.path.join(config.DATA_DIR, "firewatch.log"), encoding="utf-8")],
    )
    log = logging.getLogger("main")

    simulation = args.sim or config.is_simulation()
    log.info("FireWatch Zones - mode %s - %d zones - numéro d'urgence %s",
             "SIMULATION" if simulation else "RASPBERRY PI", len(config.ZONES), config.EMERGENCY_NUMBER)
    if config.EMERGENCY_NUMBER.strip() in ("15", "+21215"):
        log.warning("Le numéro d'urgence est le 15 : réservé au déploiement réel, PAS aux tests !")

    hw = build_hardware(simulation)
    storage = Storage()
    controller = Controller(hw, simulation, storage)

    def shutdown(*_):
        log.info("Arrêt demandé")
        controller.stop()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    if config.WEB_ENABLED and not args.no_web:
        from firewatch.web.app import create_app
        app = create_app(controller, hw, storage)
        threading.Thread(
            target=lambda: app.run(host=config.WEB_HOST, port=config.WEB_PORT, use_reloader=False),
            daemon=True, name="web").start()
        log.info("Tableau de bord : http://localhost:%d", config.WEB_PORT)

    try:
        if not args.no_calibration:
            controller.calibrate()
        controller.run()
    finally:
        storage.log_event(None, "SYSTEM", "Arrêt")
        hw.close()
        storage.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
