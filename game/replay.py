"""Save where the car went so a ghost can follow the same path."""

from __future__ import annotations

import math
from bisect import bisect_right

MAX_FRAMES = 5000

# Position in pixels, body angle in radians and wheel angle in degrees.
Pose = tuple[float, float, float, float]


def validate_frames(frames: object) -> list[list[float]] | None:
    """Check the time and position of each frame before using it."""
    if not isinstance(frames, (list, tuple)) or len(frames) > MAX_FRAMES:
        return None

    validated = []
    previous_time = -1.0
    for frame in frames:
        if not isinstance(frame, (list, tuple)) or len(frame) != 5:
            return None
        # Only accept numbers within the game's limits.
        if any(type(value) not in (int, float) or not -100_000_000 <= value <= 100_000_000
               for value in frame):
            return None
        elapsed = frame[0]
        if elapsed < 0 or elapsed <= previous_time:
            return None
        validated.append(list(frame))
        previous_time = elapsed
    return validated


class ReplayRecorder:
    """Save the car's position and angles at regular intervals."""

    def __init__(self, interval: float = 0.05) -> None:
        """Set the time in seconds between saved frames."""
        if not math.isfinite(interval) or interval < 0.0001:
            raise ValueError("Replay interval must be at least 0.0001 s.")
        self.interval = interval
        self._frames: list[list[float]] = []
        self._next_sample = 0.0

    def _record(self, elapsed: float, pose: Pose) -> None:
        x, y, angle, wheel_angle = pose
        frame = [
            round(elapsed, 4), round(x, 2), round(y, 2),
            round(angle, 4), round(wheel_angle, 2),
        ]
        if self._frames:
            last_time = self._frames[-1][0]
            if frame[0] < last_time:
                return
            if frame[0] == last_time:
                self._frames[-1] = frame
                return
        if len(self._frames) >= MAX_FRAMES:
            # Keep every other frame so long runs still fit.
            self._frames = self._frames[::2]
            self.interval *= 2
        self._frames.append(frame)

    def capture(self, elapsed: float, pose: Pose) -> None:
        """Save a frame when the next recording time arrives."""
        if elapsed + 1e-9 < self._next_sample:
            return
        self._record(elapsed, pose)
        # Count from the start to avoid falling behind over time.
        self._next_sample = (math.floor((elapsed + 1e-9) / self.interval) + 1) * self.interval

    def finish(self, elapsed: float, pose: Pose) -> list[list[float]]:
        """Add the final position and return a copy of the replay."""
        self._record(elapsed, pose)
        return [frame.copy() for frame in self._frames]


class GhostReplay:
    """Show a past run without letting it affect the player's car."""

    def __init__(self, frames: list[list[float]], *, pace_only: bool = False) -> None:
        """Keep the frame times together for quick lookup."""
        self.pace_only = pace_only
        self.frames = validate_frames(frames) or []
        self._times = [frame[0] for frame in self.frames]

    @staticmethod
    def _angle_between(start: float, end: float, ratio: float, turn: float) -> float:
        # From 359 to 1 degree, the short turn is 2 degrees.
        difference = (end - start + turn / 2) % turn - turn / 2
        return start + difference * ratio

    def pose_at(self, elapsed: float) -> Pose | None:
        """Find the car between frames or hide it after the last one."""
        if not self.frames or elapsed > self._times[-1] + 1e-9:
            return None
        if elapsed <= self._times[0] or elapsed >= self._times[-1]:
            _, x, y, angle, wheel = self.frames[0 if elapsed <= self._times[0] else -1]
            return x, y, angle, wheel

        index = bisect_right(self._times, elapsed)
        before = self.frames[index - 1]
        after = self.frames[index]
        ratio = (elapsed - before[0]) / (after[0] - before[0])
        return (
            before[1] + (after[1] - before[1]) * ratio,
            before[2] + (after[2] - before[2]) * ratio,
            self._angle_between(before[3], after[3], ratio, math.tau),
            self._angle_between(before[4], after[4], ratio, 360.0) % 360.0,
        )
