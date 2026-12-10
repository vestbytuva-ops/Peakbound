"""Fart for bilene og skjelettene. Lineær fart er i piksler per sekund."""

# Toppfart med standardmotor, tillegg per motornivå og felles reversfart.
RIDGE_SPEED = 510
TINDE_SPEED = 465
RALLY_SPEED = 495
FORMEL_SPEED = 590
SPEED_PER_ENGINE_LEVEL = 18
REVERSE_SPEED = 190

# Luftstyring: radianer/s, radianer/s² og demping per sekund.
AIR_TURN_SPEED = 10.0
AIR_TURN_ACCELERATION = 40.0
AIR_TURN_DRAG = 2.1
PEDAL_TILT_ACCELERATION = 2.8
EARLY_TURN_SPEED = 4.0  # Baneversjon 1–8 har svakere luftstyring.

# Skjelettene øker farten trinnvis, opp til en andel av toppfarten med full motoroppgradering.
SKELETON_START_SPEED = 42.0
SKELETON_SPEED_INCREASE = 75.0
SKELETON_INTERVAL_SECONDS = 10
SKELETON_MAX_SPEED_RATIO = 0.75
