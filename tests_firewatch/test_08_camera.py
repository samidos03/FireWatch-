"""Test 8 - La caméra USB prend une photo : test_camera.jpg.

Avant : `ls /dev/video*` doit montrer /dev/video0.
"""
import cv2

from broches import CAMERA_INDEX

camera = cv2.VideoCapture(CAMERA_INDEX)
camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
for _ in range(5):          # quelques images pour laisser l'exposition se régler
    ok, image = camera.read()
camera.release()
if not ok:
    raise SystemExit("Aucune image : vérifiez le câble USB et /dev/video0.")
cv2.imwrite("test_camera.jpg", image)
print(f"Photo enregistrée : test_camera.jpg ({image.shape[1]}x{image.shape[0]})")
