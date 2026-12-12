"""Appel Telegram avec la voix IA : le compte « FireWatch » appelle TG_CALL_USER et joue alerte.wav.

Réglages dans .env (à remplir soi-même, ne jamais publier) :
  TG_API_ID=...        TG_API_HASH=...     (obtenus sur my.telegram.org avec le 2e compte)
  TG_CALL_USER=WatchFire0                  (le compte qui reçoit l'appel, sans @)

1re fois, connexion du 2e compte (code reçu par Telegram) :  python3 appel_telegram.py login
Test d'appel :                                               python3 appel_telegram.py
"""
import asyncio
import os
import subprocess
import sys

from pyrogram import Client

ICI = os.path.dirname(os.path.abspath(__file__))
env = {}
if os.path.exists(os.path.join(ICI, ".env")):
    for ligne in open(os.path.join(ICI, ".env"), encoding="utf-8"):
        if "=" in ligne:
            k, v = ligne.strip().split("=", 1)
            env[k] = v

API_ID, API_HASH = int(env.get("TG_API_ID", "0")), env.get("TG_API_HASH", "")
DESTINATAIRE = env.get("TG_CALL_USER", "").lstrip("@")
AUDIO = os.path.join(ICI, "alerte.wav")
AUDIO_APPEL = os.path.join(ICI, "alerte_appel.wav")
REPETITIONS = 3             # l'annonce tourne en boucle : on l'entend quel que soit le moment où l'on décroche
SON = env.get("APPEL_SON", "sirene")      # "sirene" (son d'alerte pin-pon) ou "voix" (annonce vocale)
SIRENE = os.path.join(ICI, "sirene.wav")
DUREE_APPEL = 40 if SON == "sirene" else 90


def preparer_sirene():
    """Sirène d'alerte « pin-pon » (960 / 770 Hz, 0,5 s chacun), 45 s, WAV 48 kHz stéréo."""
    if not os.path.exists(SIRENE):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "aevalsrc=0.7*sin(2*PI*t*if(lt(mod(t\\,1)\\,0.5)\\,960\\,770)):s=48000:d=45",
                        "-ac", "2", "-c:a", "pcm_s16le", SIRENE], check=True)
    return SIRENE


def preparer_audio_appel():
    """Annonce + 1,5 s de silence, répétée REPETITIONS fois, ré-encodée en WAV 48 kHz stéréo :
    c'est le format natif des appels Telegram (évite un son déformé à la place de la voix)."""
    source = os.path.join(ICI, "alerte.mp3") if os.path.exists(os.path.join(ICI, "alerte.mp3")) and \
        os.path.getmtime(os.path.join(ICI, "alerte.mp3")) >= os.path.getmtime(AUDIO) - 5 else AUDIO
    if os.path.exists(AUDIO_APPEL) and os.path.getmtime(AUDIO_APPEL) >= os.path.getmtime(AUDIO):
        return AUDIO_APPEL
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", source,
                    "-af", f"aresample=48000,apad=pad_dur=1.5", "-ar", "48000", "-ac", "2",
                    "-c:a", "pcm_s16le", AUDIO_APPEL + ".un.wav"], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", str(REPETITIONS - 1),
                    "-i", AUDIO_APPEL + ".un.wav", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", AUDIO_APPEL],
                   check=True)
    os.remove(AUDIO_APPEL + ".un.wav")
    print("Audio de l'appel :", AUDIO_APPEL)
    return AUDIO_APPEL


def client():
    return Client(os.path.join(ICI, "firewatch_appel"), api_id=API_ID, api_hash=API_HASH)


async def appeler():
    from pytgcalls import PyTgCalls
    from pytgcalls.types import AudioQuality, MediaStream

    app = client()                                  # créé dans la boucle asyncio (Kurigram)
    appels = PyTgCalls(app)
    await appels.start()                            # démarre aussi la session Telegram
    cible = await app.get_users(DESTINATAIRE)
    print("Appel Telegram vers @" + DESTINATAIRE + "...")
    # appel privé : le téléphone sonne, l'annonce est jouée dès que l'on décroche
    await appels.play(cible.id, MediaStream(preparer_sirene() if SON == "sirene" else preparer_audio_appel(), audio_parameters=AudioQuality.HIGH,
                                                video_flags=MediaStream.Flags.IGNORE))
    await asyncio.sleep(DUREE_APPEL)
    try:
        await appels.leave_call(cible.id)
    except Exception:
        pass
    print("Appel Telegram terminé")
    try:
        await app.stop()
    except Exception:
        pass


if __name__ == "__main__":
    if not API_ID or not API_HASH or not DESTINATAIRE:
        sys.exit("Remplir TG_API_ID, TG_API_HASH et TG_CALL_USER dans .env")
    if len(sys.argv) > 1 and sys.argv[1] == "login":
        with client() as app:                         # demande le numéro puis le code Telegram
            moi = app.get_me()
            print("Connecté en tant que", moi.first_name, "- session enregistrée")
    else:
        if SON != "sirene" and not os.path.exists(AUDIO):
            sys.exit("alerte.wav absent : lancer d'abord firewatch.py une fois (il génère la voix)")
        asyncio.run(appeler())
