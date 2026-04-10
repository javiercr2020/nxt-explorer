"""
Algorithm 1 – Random Exploration.

The robot moves forward until it detects an obstacle (≤ 10 cm) or has
travelled a random distance (20–60 cm).  It then stops, records the
obstacle (if any), rotates a random angle between ±30° and ±150°, and
repeats.  No memory of visited locations is kept.
"""

import math
import random
import time

from .base import BaseAlgorithm

# Robot motion parameters
FORWARD_POWER = 55         # motor power 0-100
TURN_POWER    = 40
MIN_SEGMENT_CM = 20        # minimum straight-line segment
MAX_SEGMENT_CM = 60        # maximum straight-line segment
MIN_TURN_DEG   = 30        # minimum absolute turn angle
MAX_TURN_DEG   = 150       # maximum absolute turn angle
FORWARD_SPEED_CM_S = 10.0  # approximate forward speed (tune per robot)


class RandomExplore(BaseAlgorithm):

    NAME = "Random"
    DESCRIPTION = (
        "Moves forward a random distance, avoids obstacles, "
        "then turns a random angle.  Records all visited locations."
    )

    def run(self):
        robot = self._robot
        with robot.state_lock:
            robot.state.status = "Random exploration…"

        while not self.should_stop():
            # Pick a target segment length
            target_cm = random.uniform(MIN_SEGMENT_CM, MAX_SEGMENT_CM)
            start_x, start_y, _ = robot.get_position()

            # Move forward until obstacle or target distance reached
            robot.move_forward(FORWARD_POWER)

            while not self.should_stop():
                # Check obstacle
                if self.check_and_log_obstacle():
                    break

                # Check distance travelled
                cx, cy, _ = robot.get_position()
                travelled = math.hypot(cx - start_x, cy - start_y)
                if travelled >= target_cm:
                    robot.stop_motors()
                    break

                time.sleep(0.05)

            if self.should_stop():
                break

            # Brief pause
            time.sleep(0.15)

            # Random turn
            angle = random.uniform(MIN_TURN_DEG, MAX_TURN_DEG)
            if random.random() < 0.5:
                angle = -angle   # left
            robot.turn_degrees(angle, TURN_POWER)

            time.sleep(0.1)

        robot.stop_motors()
        with robot.state_lock:
            robot.state.status = "Random exploration stopped"
