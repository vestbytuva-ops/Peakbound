"""Keep the car and the road ahead in view."""

import math


class Camera:
    """Follow the car without copying every small bounce."""

    def __init__(self, width: int, height: int) -> None:
        """Start at the left edge of the road."""
        self.width = width
        self.height = height
        self.x = 0.0
        self.y = 0.0

    def update(self, dt: float, car_x: float, car_y: float) -> None:
        """Move the view towards the car over the last dt seconds."""
        # Leave space ahead of the car so the next hill is visible.
        if car_x < self.width * 0.10:
            target = car_x - self.width * 0.10
        else:
            target = max(0, car_x - self.width * 0.34)
        weight = 1 - math.exp(-7 * dt)
        self.x += (target - self.x) * weight
        # Keep the horizon still on flat roads.
        target_y = min(0.0, car_y - self.height * 0.54)
        self.y += (target_y - self.y) * weight
        # Keep the car above the dashboard.
        self.x = max(self.x, car_x - self.width * 0.37)
        self.y = max(self.y, car_y - self.height * 0.69)
