"""
Couche d'abstraction matérielle (HAL).

Le reste du programme ne connaît que l'interface `Hardware` ; il ignore s'il
pilote le vrai montage (hardware/real.py) ou la simulation (hardware/sim.py).
Cela permet de développer et tester toute la logique sur PC.
"""
from .. import config


def build_hardware(simulation: bool):
    if simulation:
        from .sim import SimHardware
        return SimHardware()
    from .real import RealHardware
    return RealHardware()


__all__ = ["build_hardware", "config"]
