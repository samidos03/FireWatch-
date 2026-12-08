"""Tests unitaires de la logique de décision (sans matériel) : python -m pytest"""
import pytest

from firewatch import config
from firewatch.zone import FIRE, NORMAL, WARNING, Reading, Zone, fuse_with_ai, is_high_risk, rule_level


def reading(smoke=5.0, flame=False, temp=25.0, slope=0.0, hum=50.0, amb=25.0, ai=None, conf=0.0):
    return Reading(flame, smoke, slope, temp, hum, amb, ai, conf)


def feed(zone, r, n, t0=0.0):
    t = t0
    for _ in range(n):
        zone.update(r, now=t)
        t += 1.0
    return t


def test_normal_stays_normal():
    z = Zone("A", "A")
    feed(z, reading(), 10)
    assert z.state == NORMAL


def test_fire_needs_confirmation_samples():
    z = Zone("A", "A")
    fire = reading(smoke=70, flame=True, temp=65)
    feed(z, fire, config.CONFIRM_SAMPLES - 1)
    assert z.state == NORMAL                # pas encore confirmé
    z.update(fire, now=100)
    assert z.state == FIRE and z.fire_since == 100


def test_flame_alone_is_only_warning():
    """Un reflet solaire sur le capteur IR ne doit pas déclencher l'appel."""
    z = Zone("A", "A")
    feed(z, reading(flame=True), 5)
    assert z.state == WARNING


def test_hysteresis_and_clear_time():
    z = Zone("A", "A")
    t = feed(z, reading(smoke=70, flame=True, temp=65), 3)
    assert z.state == FIRE
    # fumée entre les seuils OFF et ON : on reste en FEU (hystérésis)
    t = feed(z, reading(smoke=config.SMOKE_FIRE_OFF + 5, temp=30), 30, t)
    assert z.state == FIRE
    # air propre : il faut CLEAR_SECONDS de calme avant de redescendre
    feed(z, reading(), config.CLEAR_SECONDS, t)
    assert z.state == FIRE
    feed(z, reading(), 2, t + config.CLEAR_SECONDS)
    assert z.state == NORMAL


def test_dry_weather_lowers_thresholds():
    smoke = config.SMOKE_WARN_ON * 0.9      # sous le seuil normal
    assert rule_level(reading(smoke=smoke), NORMAL, high_risk=False) == NORMAL
    assert rule_level(reading(smoke=smoke), NORMAL, high_risk=True) == WARNING
    assert is_high_risk(36, 15) and not is_high_risk(36, 60)


def test_ai_confirms_fire_only_with_rule_warning():
    assert fuse_with_ai(WARNING, reading(ai=FIRE, conf=0.9)) == FIRE
    assert fuse_with_ai(NORMAL, reading(ai=FIRE, conf=0.9)) == WARNING   # IA seule = pré-alerte
    assert fuse_with_ai(WARNING, reading(ai=FIRE, conf=0.5)) == WARNING  # confiance trop faible
    assert fuse_with_ai(FIRE, reading(ai=NORMAL, conf=0.99)) == FIRE     # l'IA ne baisse jamais


def test_ack_and_rearm_on_escalation():
    z = Zone("A", "A")
    t = feed(z, reading(smoke=30), 3)
    assert z.state == WARNING
    assert z.acknowledge() is not None and z.acknowledged
    feed(z, reading(smoke=70, flame=True, temp=65), 3, t)
    assert z.state == FIRE and not z.acknowledged   # aggravation -> buzzer réarmé


def test_false_alarm_resets():
    z = Zone("A", "A")
    feed(z, reading(smoke=70, flame=True, temp=65), 3)
    ev = z.declare_false_alarm()
    assert ev.kind == "FALSE_ALARM" and z.state == NORMAL and z.fire_since is None


def test_sensor_fault():
    z = Zone("A", "A")
    for _ in range(config.SENSOR_FAULT_LIMIT):
        z.report_sensor(False)
    assert z.fault
    z.report_sensor(True)
    assert not z.fault
