"""Set car and skeleton speeds in pixels per second."""

# Base top speeds, speed gained per engine level, and reverse speed.
RIDGE_SPEED = 510
SUMMIT_SPEED = 465
RALLY_SPEED = 495
FORMULA_SPEED = 590
SPEED_PER_ENGINE_LEVEL = 18
REVERSE_SPEED = 190

# Air control uses radians per second, angular acceleration, and drag.
AIR_TURN_SPEED = 10.0
AIR_TURN_ACCELERATION = 40.0
AIR_TURN_DRAG = 2.1
PEDAL_TILT_ACCELERATION = 2.8
EARLY_TURN_SPEED = 4.0  # Course versions 1-8 have weaker air control.

# Skeleton speed rises in steps up to a fraction of the upgraded top speed.
SKELETON_START_SPEED = 42.0
SKELETON_SPEED_INCREASE = 75.0
SKELETON_INTERVAL_SECONDS = 10
SKELETON_MAX_SPEED_RATIO = 0.75
