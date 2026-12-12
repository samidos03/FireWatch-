"""Tableau de bord web FireWatch v2 (Flask, port 5000) : état en direct, capteurs, photo, journal."""
import logging
import os
import threading

import time

from flask import Flask, Response, jsonify, request, send_from_directory

ICI = os.path.dirname(os.path.abspath(__file__))


def demarrer(etat, photos, actions, port=5000, video=None):
    """etat() -> dict ; photos = dossier des photos ; actions = {"photo": f, "silence": f} ;
    video(apres) -> (numéro, JPEG) de la caméra IA, image plus récente que `apres` (vidéo en direct)."""
    app = Flask(__name__)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    @app.get("/")
    def accueil():
        return send_from_directory(ICI, "dashboard.html")

    @app.get("/logo.jpg")
    def logo():
        return send_from_directory(ICI, "logo.jpg")

    @app.get("/api/etat")
    def api_etat():
        return jsonify(etat())

    @app.get("/photos/<nom>")
    def photo(nom):
        return send_from_directory(photos, nom)

    @app.get("/image.jpg")
    def image_video():
        """Image suivante de la caméra IA : la page l'appelle en boucle (reprise automatique si coupure)."""
        try:
            n, jpg = video(int(request.args.get("apres", -1))) if video else (-1, None)
        except Exception:
            n, jpg = -1, None
        if not jpg:
            return Response(status=204)
        return Response(jpg, mimetype="image/jpeg",
                        headers={"X-Image": str(n), "Cache-Control": "no-store"})

    @app.get("/video")
    def flux_video():
        """Flux MJPEG (pour VLC ou un autre lecteur)."""
        def images():
            n = -1
            while True:
                try:
                    n, jpg = video(n) if video else (-1, None)
                except Exception:
                    jpg = None
                if not jpg:
                    time.sleep(0.5)
                    continue
                yield (b"--image\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode()
                       + b"\r\n\r\n" + jpg + b"\r\n")
        return Response(images(), mimetype="multipart/x-mixed-replace; boundary=image")

    @app.post("/api/<action>")
    def api_action(action):
        if action not in actions:
            return jsonify(ok=False), 404
        threading.Thread(target=actions[action], daemon=True).start()
        return jsonify(ok=True)

    threading.Thread(target=lambda: app.run(host="::", port=port, threaded=True, use_reloader=False),
                     daemon=True).start()
    print(f"Tableau de bord : http://<IP du Pi>:{port}")
