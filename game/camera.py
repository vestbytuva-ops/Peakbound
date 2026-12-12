import math


class Camera:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.x = 0.0
        self.y = 0.0

    def update(self, dt, car_x, car_y, *, follow_valleys=True):
        # Leave space ahead of the car so the next hill is visible.
        if car_x < self.width * 0.10:
            target = car_x - self.width * 0.10
        else:
            target = max(0, car_x - self.width * 0.34)
        weight = 1 - math.exp(-7 * dt)
        self.x += (target - self.x) * weight
        # Follow the car uphill and keep the horizon steady on level roads.
        target_y = min(0.0, car_y - self.height * 0.54)
        self.y += (target_y - self.y) * weight
        if follow_valleys:
            # Limit camera lag before the car reaches the dial or distance counter.
            self.x = max(self.x, car_x - self.width * 0.37)
            self.y = max(self.y, car_y - self.height * 0.69)
