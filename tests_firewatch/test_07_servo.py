"""Test 7 - Le servo SG90 vise les limites des 4 zones : 0°, 45°, 90°, 135°, 180°.

Le servo doit être alimenté par le LM2596 n°1 (5 V), jamais par le 5 V du Pi.
"""
from time import sleep

from gpiozero import AngularServo

from broches import SERVO, SERVO_MAX_PULSE, SERVO_MIN_PULSE

servo = AngularServo(SERVO, min_angle=0, max_angle=180,
                     min_pulse_width=SERVO_MIN_PULSE, max_pulse_width=SERVO_MAX_PULSE)
for angle in (0, 45, 90, 135, 180, 90):
    zone = "ABCD"[min(int(angle // 45), 3)]
    print(f"Angle {angle:>3}°  (zone {zone})")
    servo.angle = angle
    sleep(1.5)
servo.detach()   # coupe le signal : évite que le servo tremble
print("Test terminé : la tête doit être revenue à 90° (droit devant).")
