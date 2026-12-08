"""
Configuration centrale de FireWatch Zones.

Toutes les broches sont en numérotation BCM (GPIOxx), voir docs/cablage.md.
Modifier ce fichier pour adapter le montage sans toucher au reste du code.
"""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------------------
# Mode d'exécution
# ---------------------------------------------------------------------------
# "auto" : simulation sur PC, matériel réel sur Raspberry Pi (auto-détection)
# Forçable avec la variable d'environnement FIREWATCH_SIM=1 / 0
SIMULATION = os.environ.get("FIREWATCH_SIM", "auto")

# ---------------------------------------------------------------------------
# Zones surveillées (4 zones)
# ---------------------------------------------------------------------------
# Chaque zone = 1 capteur de flamme (GPIO) + 1 MQ-2 (canal MCP3008)
#             + 1 DS18B20 (1-Wire) + 1 LED rouge
# spoken : nom prononcé par la voix IA dans l'appel
ZONES = [
    {"id": "A", "name": "Zone A - Nord", "spoken": "zone A, secteur nord",
     "flame_pin": 17, "mq2_channel": 0, "ds18b20_id": None, "led_pin": 5},
    {"id": "B", "name": "Zone B - Est", "spoken": "zone B, secteur est",
     "flame_pin": 27, "mq2_channel": 1, "ds18b20_id": None, "led_pin": 6},
    {"id": "C", "name": "Zone C - Sud", "spoken": "zone C, secteur sud",
     "flame_pin": 22, "mq2_channel": 2, "ds18b20_id": None, "led_pin": 13},
    {"id": "D", "name": "Zone D - Ouest", "spoken": "zone D, secteur ouest",
     "flame_pin": 26, "mq2_channel": 3, "ds18b20_id": None, "led_pin": 19},
]
# ds18b20_id : adresse ROM (ex "28-3c01d607a1b2") ; None = attribution dans
# l'ordre de détection, ou repli sur la température ambiante du DHT22.

# Coordonnées GPS de chaque zone (dictées par la voix IA aux secours)
ZONE_GPS = {
    "A": (31.6420, -8.0080),
    "B": (31.6380, -8.0010),
    "C": (31.6330, -8.0060),
    "D": (31.6370, -8.0130),
}
SITE_NAME = "forêt de démonstration FireWatch"  # lieu annoncé dans l'appel

# Les modules capteur de flamme (LM393) sortent LOW quand une flamme est vue
FLAME_ACTIVE_LOW = True

# ---------------------------------------------------------------------------
# Autres broches
# ---------------------------------------------------------------------------
DHT22_PIN = 25          # Température / humidité ambiante (risque météo)
STATUS_LED_PIN = 12     # LED verte "système OK"
BUZZER_PIN = 23         # Buzzer actif (via transistor NPN)
BTN_ACK_PIN = 20        # court : couper le buzzer | long (3 s) : fausse alarme
BTN_MODE_PIN = 21       # AUTO / MANUEL
BTN_NEXT_PIN = 16       # court : page LCD suivante | long (2 s) : appeler le 15 (MANUEL)

LCD_I2C_ADDRESS = 0x27  # 0x27 ou 0x3F selon le module PCF8574 (i2cdetect -y 1)
LCD_COLS, LCD_ROWS = 16, 2

# ---------------------------------------------------------------------------
# Seuils de décision (avec hystérésis)
# ---------------------------------------------------------------------------
# Fumée en % au-dessus de la ligne de base calibrée au démarrage (0..100)
SMOKE_WARN_ON = 25.0
SMOKE_WARN_OFF = 15.0
SMOKE_FIRE_ON = 55.0
SMOKE_FIRE_OFF = 40.0
SMOKE_SLOPE_WARN = 1.5  # %/s : montée rapide de fumée
TEMP_WARN_ON = 45.0     # °C au sol
TEMP_FIRE_ON = 60.0

# Risque météo : air chaud ET sec -> seuils de fumée abaissés
DRY_HUMIDITY = 30.0
HOT_TEMPERATURE = 32.0
HIGH_RISK_FACTOR = 0.8

CONFIRM_SAMPLES = 3     # mesures consécutives pour monter de niveau
CLEAR_SECONDS = 15      # durée de calme pour redescendre
SENSOR_FAULT_LIMIT = 5  # lectures invalides avant défaut capteur

# ---------------------------------------------------------------------------
# Intelligence artificielle
# ---------------------------------------------------------------------------
AI_ENABLED = True
AI_MODEL_PATH = os.path.join(BASE_DIR, "firewatch", "ai", "fire_model.joblib")
AI_CONFIDENCE = 0.70

# Voix IA (synthèse vocale neuronale Piper, hors ligne sur le Pi)
#   modèle : https://huggingface.co/rhasspy/piper-voices (fr_FR-siwis-medium)
PIPER_BIN = os.environ.get("FIREWATCH_PIPER", "piper")
PIPER_VOICE = os.path.join(BASE_DIR, "voices", "fr_FR-siwis-medium.onnx")
TTS_FALLBACK = "espeak-ng"      # voix de secours si Piper est absent
AUDIO_DEVICE = "plughw:1,0"     # carte son USB reliée au micro du module GSM (aplay -l)
VOICE_REPEAT = 3                # le message est répété 3 fois pendant l'appel

# ---------------------------------------------------------------------------
# Appel d'urgence au 15 (Protection Civile) - module GSM en UART
# ---------------------------------------------------------------------------
# !!! SÉCURITÉ / LÉGALITÉ !!!
# Pendant le développement, les tests et la SOUTENANCE, utilisez le numéro
# d'un membre de l'équipe. Composer le 15 pour un test est un appel abusif
# aux secours (interdit). "15" ne doit être configuré qu'en déploiement réel,
# en accord avec la Protection Civile.
GSM_ENABLED = True
GSM_PORT = "/dev/serial0"       # UART du Pi : GPIO14 (TX) / GPIO15 (RX)
GSM_BAUD = 9600
EMERGENCY_NUMBER = os.environ.get("FIREWATCH_EMERGENCY", "+212600000000")
CALL_ANSWER_TIMEOUT_S = 45      # attente du décroché
CALL_RETRIES = 3                # nouvelles tentatives si pas de réponse / occupé
CALL_RETRY_DELAY_S = 20

# AUTO : l'appel part EMERGENCY_DELAY_S après la confirmation d'un FEU, sauf
# si l'opérateur le déclare "fausse alarme" (appui long ACK / bouton web) ;
# immédiatement si EMERGENCY_MULTI_ZONE zones brûlent en même temps.
# MANUEL : aucun appel automatique, l'opérateur décide (appui long NEXT / web).
EMERGENCY_DELAY_S = 30
EMERGENCY_MULTI_ZONE = 2
EMERGENCY_REPEAT_S = 600        # nouvel appel si le feu persiste 10 min après

# ---------------------------------------------------------------------------
# Boucle, journalisation, réseau
# ---------------------------------------------------------------------------
LOOP_PERIOD_S = 1.0
LOG_PERIOD_S = 5.0
CALIBRATION_SECONDS = 10
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "firewatch.db")

WEB_ENABLED = True
WEB_HOST = "0.0.0.0"
WEB_PORT = 5000

# Notification Telegram optionnelle (bonus IoT) - désactivée si non configurée
TELEGRAM_TOKEN = os.environ.get("FIREWATCH_TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("FIREWATCH_TELEGRAM_CHAT", "")
NOTIFY_COOLDOWN_S = 120


def is_simulation() -> bool:
    """Décide du mode : explicite via config/env, sinon auto-détection du Raspberry Pi."""
    value = str(SIMULATION).lower()
    if value in ("1", "true", "yes"):
        return True
    if value in ("0", "false", "no"):
        return False
    try:
        with open("/proc/device-tree/model") as f:
            return "raspberry pi" not in f.read().lower()
    except OSError:
        return True
