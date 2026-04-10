"""
Algorithm 2 – No-Revisit Random Exploration.

Identical to Algorithm 1 but maintains a grid of visited cells.
Before choosing a direction the algorithm checks which candidate
headings lead to unvisited cells and prefers those.  If the robot
is completely surrounded by visited/obstacle cells it falls back to
random behaviour.

Grid cell size: CELL_CM × CELL_CM centimetres.
"""

import math
import random
import time

from .base import BaseAlgorithm

CELL_CM        = 15          # grid resolution
FORWARD_POWER  = 55
TURN_POWER     = 40
SEGMENT_CM     = 35          # fixed forward step per iteration
TURN_CANDIDATES = [0, 45, 90, 135, 180, -45, -90, -135]  # degrees relative


def _cell(x: float, y: float):
    """Quantise (x, y) to a grid cell key."""
    return (int(x // CELL_CM), int(y // CELL_CM))


def _predict_cell(x: float, y: float, heading_rad: float, dist: float = SEGMENT_CM):
    """Predict which cell the robot will occupy after moving `dist` cm."""
    nx = x + dist * math.cos(heading_rad)
    ny = y + dist * math.sin(heading_rad)
    return _cell(nx, ny)


class NoRevisitExplore(BaseAlgorithm):

    NAME = "No-Revisit"
    DESCRIPTION = (
        "Like Random but prefers directions that lead to unvisited cells. "
        "Visited cells are tracked and written to the log file."
    )

    def __init__(self, robot, threshold_cm: int = 10):
        super().__init__(robot, threshold_cm=threshold_cm)
        self._visited: set = set()
        self._obstacle_cells: set = set()

    def run(self):
        robot = self._robot
        with robot.state_lock:
            robot.state.status = "No-revisit exploration…"

        while not self.should_stop():
            x, y, hdeg = robot.get_position()
            h_rad = math.radians(hdeg)

            # Mark current cell as visited
            current_cell = _cell(x, y)
            self._visited.add(current_cell)

            # Choose next heading
            chosen_rel = self._pick_direction(x, y, h_rad)

            # Turn if needed
            if abs(chosen_rel) > 5:
                robot.turn_degrees(chosen_rel, TURN_POWER)
                if self.should_stop():
                    break
                time.sleep(0.1)

            # Move one segment
            robot.move_forward(FORWARD_POWER)
            start_x, start_y, _ = robot.get_position()

            while not self.should_stop():
                if self.check_and_log_obstacle():
                    # Mark the cell ahead as an obstacle
                    ox, oy, ohdeg = robot.get_position()
                    self._obstacle_cells.add(
                        _predict_cell(ox, oy, math.radians(ohdeg), 5))
                    break

                cx, cy, _ = robot.get_position()
                if math.hypot(cx - start_x, cy - start_y) >= SEGMENT_CM:
                    robot.stop_motors()
                    break

                time.sleep(0.05)

            time.sleep(0.1)

        robot.stop_motors()
        with robot.state_lock:
            robot.state.status = "No-revisit exploration stopped"

    # ------------------------------------------------------------------
    # Direction selection
    # ------------------------------------------------------------------

    def _pick_direction(self, x: float, y: float, h_rad: float) -> float:
        """
        Return the best relative turn angle (degrees) to reach an
        unvisited cell.  Falls back to a random unblocked direction.
        """
        unvisited_candidates = []
        all_candidates = []

        for rel_deg in TURN_CANDIDATES:
            new_h = h_rad + math.radians(rel_deg)
            cell = _predict_cell(x, y, new_h)
            if cell not in self._obstacle_cells:
                all_candidates.append(rel_deg)
                if cell not in self._visited:
                    unvisited_candidates.append(rel_deg)

        if unvisited_candidates:
            # Prefer the direction closest to straight-ahead among unvisited
            return min(unvisited_candidates, key=abs)
        if all_candidates:
            return random.choice(all_candidates)
        # Fully trapped – just reverse and pick random turn
        return 180
