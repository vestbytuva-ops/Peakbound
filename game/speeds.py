"""Set car and skeleton speeds in pixels per second."""

# Base top speeds, speed gained per engine level, and reverse speed.
RIDGE_SPEED = 510
SUMMIT_SPEED = 465
RALLY_SPEED = 495
FORMULA_SPEED = 590
SPEED_PER_ENGINE_LEVEL = 18
REVERSE_SPEED = 190

# These values control how fast the car turns in the air.
AIR_TURN_SPEED = 10.0
AIR_TURN_ACCELERATION = 40.0
AIR_TURN_DRAG = 2.1
PEDAL_TILT_ACCELERATION = 2.8


# Skeletons keep pace with engine upgrades.
SKELETON_JOG_RATIO = 0.70
SKELETON_RUN_RATIO = 0.90
SKELETON_SPRINT_RATIO = 1.35
SKELETON_RAMP_SECONDS = 45
