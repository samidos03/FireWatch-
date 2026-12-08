"""Test d'intégration : feu simulé -> FEU confirmé -> appel au numéro d'urgence."""
import pytest

from firewatch import config
from firewatch.controller import AUTO, MANUAL, Controller
from firewatch.hardware.sim import SimHardware
from firewatch.storage import Storage
from firewatch.zone import FIRE


class FakeCaller:
    """Remplace le module GSM : enregistre les demandes d'appel."""
    def __init__(self):
        self.calls = []
        self.in_call = False
        self.last_status = None
        self.last_message = None
        self.call_log = []

        class _V:
            engine, last_latency_ms = None, None

        class _M:
            ready, signal = True, 20
        self.voice, self.modem = _V(), _M()

    def request_call(self, zones, t, h):
        self.calls.append([z.id for z in zones])
        return "msg"


@pytest.fixture
def ctl(tmp_path):
    hw = SimHardware()
    c = Controller(hw, True, Storage(str(tmp_path / "t.db")), caller=FakeCaller())
    c.model.model = None  # logique à règles seule, déterministe
    return c, hw


def run(c, hw, seconds, t0=0.0):
    t = t0
    for _ in range(seconds):
        hw.world._last -= 1.0      # fait avancer la simulation d'1 s
        c.step(now=t)
        t += 1.0
    return t


def test_auto_call_after_delay(ctl):
    c, hw = ctl
    t = run(c, hw, 3)
    hw.world.set_scenario("B", "fire")
    t = run(c, hw, 25, t)
    assert c.zones[1].state == FIRE
    assert c.caller.calls == []                 # compte à rebours en cours
    run(c, hw, config.EMERGENCY_DELAY_S + 2, t)
    assert c.caller.calls == [["B"]]


def test_false_alarm_cancels_call(ctl):
    c, hw = ctl
    hw.world.set_scenario("A", "fire")
    t = run(c, hw, 25)
    assert c.zones[0].state == FIRE
    hw.world.set_scenario("A", "normal")
    c.declare_false_alarm("A")
    run(c, hw, config.EMERGENCY_DELAY_S + 5, t)
    assert c.caller.calls == []


def test_multi_zone_calls_immediately(ctl):
    c, hw = ctl
    hw.world.set_scenario("A", "fire")
    hw.world.set_scenario("C", "fire")
    run(c, hw, 25)
    assert c.caller.calls and set(c.caller.calls[0]) == {"A", "C"}


def test_manual_mode_never_calls_alone(ctl):
    c, hw = ctl
    c.toggle_mode()
    assert c.mode == MANUAL
    hw.world.set_scenario("D", "fire")
    run(c, hw, 25 + config.EMERGENCY_DELAY_S)
    assert c.caller.calls == []
    assert c.manual_call() and c.caller.calls == [["D"]]
