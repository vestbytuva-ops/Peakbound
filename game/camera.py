import math


class Camera:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.x = 0.0
        self.y = 0.0

    def update(self, dt, car_x, car_y):
        # Vis mer bane foran bilen. Kameraet kan følge bilen forbi målflagget.
        if car_x < self.width * 0.10:
            target = car_x - self.width * 0.10
        else:
            target = max(0, car_x - self.width * 0.34)
        weight = 1 - math.exp(-7 * dt)
        self.x += (target - self.x) * weight
        # I dalen står kameraet stille i høyden. På vei opp følger det bilen.
        target_y = min(0.0, car_y - self.height * 0.54)
        self.y += (target_y - self.y) * weight
