"""Interface commune aux implémentations réelle et simulée."""
from typing import Callable, Dict, Optional, Tuple

# Modes des LEDs et motifs du buzzer
LED_OFF, LED_ON, LED_SLOW, LED_FAST = "off", "on", "slow", "fast"
BUZZ_OFF, BUZZ_WARN, BUZZ_ALARM = "off", "warn", "alarm"


class Hardware:
    """Contrat minimal que doit respecter chaque implémentation."""

    # --- Capteurs -----------------------------------------------------------
    def read_flame(self, zone_id: str) -> bool:
        """True si une flamme est détectée dans la zone."""
        raise NotImplementedError

    def read_smoke_raw(self, zone_id: str) -> float:
        """Tension MQ-2 normalisée 0.0..1.0 (lecture MCP3008)."""
        raise NotImplementedError

    def read_zone_temp(self, zone_id: str) -> Optional[float]:
        """Température de la zone (DS18B20) en °C, None si indisponible."""
        raise NotImplementedError

    def read_ambient(self) -> Tuple[Optional[float], Optional[float]]:
        """(température °C, humidité %) du DHT22, (None, None) si échec."""
        raise NotImplementedError

    # --- Actionneurs --------------------------------------------------------
    def set_zone_led(self, zone_id: str, mode: str) -> None:
        raise NotImplementedError

    def set_status_led(self, mode: str) -> None:
        raise NotImplementedError

    def set_buzzer(self, pattern: str) -> None:
        raise NotImplementedError

    # --- IHM ----------------------------------------------------------------
    def lcd_write(self, line1: str, line2: str) -> None:
        raise NotImplementedError

    def bind_buttons(self, handlers: Dict[str, Callable[[], None]]) -> None:
        """handlers : clés 'ack', 'ack_long', 'mode', 'next', 'next_long'.
        Les appels arrivent depuis des threads gpiozero / Flask."""
        raise NotImplementedError

    def close(self) -> None:
        pass
