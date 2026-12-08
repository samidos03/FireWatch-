"""Tableau de bord web local (Flask) : état des 4 zones, journal, commandes, simulation."""
import logging
import os

from flask import Flask, abort, jsonify, render_template, request

log = logging.getLogger(__name__)


def create_app(controller, hw, storage) -> Flask:
    app = Flask(__name__, template_folder=os.path.join(os.path.dirname(__file__), "templates"))
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    zone_ids = {z.id for z in controller.zones}

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/status")
    def status():
        data = controller.status()
        if hasattr(hw, "snapshot"):
            data["sim"] = hw.snapshot()
        return jsonify(data)

    @app.get("/api/events")
    def events():
        return jsonify(storage.recent_events(int(request.args.get("limit", 30))))

    @app.get("/api/history/<zone>")
    def history(zone):
        if zone not in zone_ids:
            abort(404)
        return jsonify(storage.history(zone, int(request.args.get("seconds", 600))))

    @app.post("/api/ack")
    def ack():
        controller.acknowledge(request.json.get("zone") if request.is_json else None)
        return jsonify(ok=True)

    @app.post("/api/false_alarm")
    def false_alarm():
        controller.declare_false_alarm(request.json.get("zone") if request.is_json else None)
        return jsonify(ok=True)

    @app.post("/api/mode")
    def mode():
        controller.toggle_mode()
        return jsonify(ok=True, mode=controller.mode)

    @app.post("/api/call")
    def call():
        return jsonify(ok=controller.manual_call())

    # --- Simulation uniquement -------------------------------------------
    @app.post("/api/sim/<zone>/<scenario>")
    def sim(zone, scenario):
        if not hasattr(hw, "world") or zone not in zone_ids:
            abort(404)
        try:
            hw.world.set_scenario(zone, scenario)
        except ValueError:
            abort(400)
        return jsonify(ok=True)

    @app.post("/api/sim/weather/<state>")
    def sim_weather(state):
        if not hasattr(hw, "world"):
            abort(404)
        hw.world.set_dry_weather(state == "dry")
        return jsonify(ok=True)

    @app.post("/api/sim/button/<name>")
    def sim_button(name):
        if not hasattr(hw, "press") or name not in ("ack", "ack_long", "mode", "next", "next_long"):
            abort(404)
        hw.press(name)
        return jsonify(ok=True)

    return app
