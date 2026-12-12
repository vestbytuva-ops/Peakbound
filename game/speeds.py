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

# Escape uses the top speed of the engine fitted for this run.
SKELETON_JOG_RATIO = 0.70
SKELETON_RUN_RATIO = 0.90
SKELETON_SPRINT_RATIO = 1.35
SKELETON_RAMP_SECONDS = 45

# Ghost races from course versions 1-19 use the original speed steps.
SKELETON_START_SPEED = 42.0
SKELETON_SPEED_INCREASE = 75.0
SKELETON_INTERVAL_SECONDS = 10
SKELETON_MAX_SPEED_RATIO = 0.75
