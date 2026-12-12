"""FireWatch v2 - SIMULATION (sans matériel).

Même logique que firewatch.py (une zone, capteur de flamme IR, LED verte/rouge,
alerte Telegram), mais le capteur et les LED sont simulés dans une page web :
  - bouton « Approcher une flamme » / « Retirer la flamme » = le capteur IR ;
  - deux LED dessinées (verte / rouge qui clignote) ;
  - l'alerte Telegram part VRAIMENT si le fichier .env contient la clé du bot.

Lancer :  python firewatch_sim.py      puis ouvrir http://localhost:8080
(sur le Pi, depuis le PC : http://[adresse IPv6 du Pi]:8080)
"""
import os
import threading
import time
import urllib.parse
import urllib.request

from flask import Flask, jsonify

ZONE, GPS = "Zone A - Nord", "31.6420, -8.0080"
CONFIRMATIONS = 3        # lectures « flamme » de suite avant l'alerte
RETOUR_NORMAL_S = 5      # secondes sans flamme avant le retour au vert
PERIODE_S = 0.2

# --- Clé Telegram lue dans .env (jamais écrite dans le code) ----------------
env = {}
fichier_env = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(fichier_env):
    for ligne in open(fichier_env, encoding="utf-8"):
        if "=" in ligne:
            k, v = ligne.strip().split("=", 1)
            env[k] = v
TOKEN, CHAT = env.get("TELEGRAM_TOKEN", ""), env.get("TELEGRAM_CHAT", "")

# --- État simulé -------------------------------------------------------------
etat = {"flamme_presente": False, "feu": False, "verte": True, "rouge": False,
        "journal": [], "telegram": "configuré" if TOKEN and CHAT else "non configuré (.env absent)"}
verrou = threading.Lock()


def journal(msg):
    ligne = f"{time.strftime('%H:%M:%S')}  {msg}"
    try:
        print(ligne, flush=True)
    except UnicodeEncodeError:            # console Windows sans emoji
        print(ligne.encode("ascii", "replace").decode(), flush=True)
    with verrou:
        etat["journal"].insert(0, ligne)
        del etat["journal"][30:]


def telegram(texte):
    if not TOKEN or not CHAT:
        journal("Telegram non configuré : message affiché ici seulement")
        return
    data = urllib.parse.urlencode({"chat_id": CHAT, "text": texte}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data, timeout=10)
        journal("Telegram envoyé ✔")
    except Exception as e:
        journal(f"Échec Telegram : {e}")


def alerte(texte):
    journal("ALERTE : " + texte.replace("\n", " | "))
    threading.Thread(target=telegram, args=(texte,), daemon=True).start()


def surveillance():
    """Boucle identique à firewatch.py ; seul le capteur est simulé."""
    vus, dernier_vu = 0, 0.0
    journal(f"FireWatch (simulation) démarré - surveillance de {ZONE}")
    while True:
        with verrou:
            flamme = etat["flamme_presente"]
            feu = etat["feu"]
        if flamme:
            vus += 1
            dernier_vu = time.time()
        else:
            vus = 0
        if not feu and vus >= CONFIRMATIONS:
            with verrou:
                etat.update(feu=True, verte=False, rouge=True)
            h = time.strftime("%H:%M:%S")
            journal("FEU DÉTECTÉ - LED rouge")
            alerte(f"🔥 ALERTE FEU - {ZONE}\nHeure : {h}\nGPS : {GPS}\nCapteur IR : flamme détectée")
        elif feu and time.time() - dernier_vu > RETOUR_NORMAL_S:
            with verrou:
                etat.update(feu=False, verte=True, rouge=False)
            journal("Retour à la normale - LED verte")
            alerte(f"✅ {ZONE} : plus de flamme détectée, retour à la normale")
        time.sleep(PERIODE_S)


# --- Page web ----------------------------------------------------------------
app = Flask(__name__)

PAGE = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>FireWatch v2 - simulation</title>
<style>
body{margin:0;font:16px/1.5 system-ui,sans-serif;background:#eef2ec;color:#14301c}
header{background:#1f5a2a;color:#fff;padding:16px 22px}header h1{margin:0;font-size:24px}
header p{margin:4px 0 0;color:#cfe6d5}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px;padding:20px;max-width:1100px;margin:auto}
@media(max-width:800px){main{grid-template-columns:minmax(0,1fr)}}
.card{background:#fff;border:1px solid #d5dfd6;border-radius:14px;padding:18px}
h2{margin:0 0 12px;font-size:15px;text-transform:uppercase;letter-spacing:.5px;color:#1f5a2a}
.etat{font-size:34px;font-weight:800;padding:10px 18px;border-radius:12px;text-align:center;color:#fff;background:#2e7d3a}
.etat.feu{background:#d93a26}
.leds{display:flex;gap:40px;justify-content:center;margin:22px 0 8px}
.led{text-align:center;font-weight:600}
.led i{display:block;width:70px;height:70px;border-radius:50%;margin:0 auto 8px;background:#c9d3cb;border:4px solid #9aa59c}
.led.v.on i{background:#2ecc51;border-color:#1f9a3e;box-shadow:0 0 28px #2ecc51}
.led.r.on i{background:#ff4a3d;border-color:#b52a20;box-shadow:0 0 28px #ff4a3d;animation:bl .4s infinite}
@keyframes bl{50%{opacity:.25}}
button{font:600 17px system-ui;padding:14px 18px;border-radius:10px;border:0;cursor:pointer;min-height:48px;width:100%}
.b1{background:#e8691c;color:#fff}.b2{background:#fff;border:2px solid #1f5a2a;color:#1f5a2a;margin-top:10px}
.capteur{display:flex;align-items:center;gap:14px;margin-bottom:14px}
.capteur b{font-size:20px}.muted{color:#5f7366;font-size:14px}
ul{list-style:none;margin:0;padding:0;max-height:330px;overflow:auto;font:13px ui-monospace,Consolas,monospace}
li{padding:5px 0;border-bottom:1px solid #e3ebe4}
</style></head><body>
<header><h1>🔥 FireWatch v2 - simulation</h1>
<p>Zone A - Nord · capteur de flamme IR et LED simulés · alerte Telegram réelle si la clé est configurée</p></header>
<main>
<div class="card"><h2>Zone A - Nord</h2>
  <div class="etat" id="etat">NORMAL</div>
  <div class="leds"><div class="led v" id="lv"><i></i>LED verte<br><span class="muted">broche 29</span></div>
       <div class="led r" id="lr"><i></i>LED rouge<br><span class="muted">broche 31</span></div></div>
  <p class="muted" style="text-align:center">Telegram : <b id="tg">-</b></p>
</div>
<div class="card"><h2>Capteur de flamme IR (simulé)</h2>
  <div class="capteur"><span style="font-size:42px" id="ico">🌲</span>
    <div><b id="cap">rien</b><div class="muted">D0 sur la broche 11 · alerte après 3 lectures, retour au vert après 5 s sans flamme</div></div></div>
  <button class="b1" onclick="act('on')">🔥 Approcher une flamme</button>
  <button class="b2" onclick="act('off')">Retirer la flamme</button>
</div>
<div class="card" style="grid-column:1/-1"><h2>Journal</h2><ul id="log"></ul></div>
</main>
<script>
async function act(x){await fetch('/flamme/'+x,{method:'POST'});maj();}
async function maj(){
  const s=await (await fetch('/etat')).json();
  const e=document.getElementById('etat'); e.textContent=s.feu?'🔥 FEU DÉTECTÉ':'NORMAL'; e.className='etat'+(s.feu?' feu':'');
  document.getElementById('lv').className='led v'+(s.verte?' on':'');
  document.getElementById('lr').className='led r'+(s.rouge?' on':'');
  document.getElementById('cap').textContent=s.flamme_presente?'FLAMME !':'rien';
  document.getElementById('ico').textContent=s.flamme_presente?'🔥':'🌲';
  document.getElementById('tg').textContent=s.telegram;
  const ul=document.getElementById('log'); ul.innerHTML='';
  for(const l of s.journal){const li=document.createElement('li');li.textContent=l;ul.appendChild(li);}
}
maj(); setInterval(maj,400);
</script></body></html>"""


@app.get("/")
def index():
    return PAGE


@app.get("/etat")
def lire_etat():
    with verrou:
        return jsonify(etat)


@app.post("/flamme/<action>")
def flamme(action):
    with verrou:
        etat["flamme_presente"] = action == "on"
    journal("Capteur : flamme approchée" if action == "on" else "Capteur : flamme retirée")
    return jsonify(ok=True)


if __name__ == "__main__":
    threading.Thread(target=surveillance, daemon=True).start()
    print("Ouvrir http://localhost:8080  (Ctrl+C pour arrêter)")
    app.run(host="::", port=8080)
