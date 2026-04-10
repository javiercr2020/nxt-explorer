"""
Algorithm 3 – Systematic (Boustrophedon / Lawnmower) Mapping.

The robot sweeps the area in parallel rows, covering each strip once.
Row spacing equals STRIP_WIDTH_CM (slightly wider than the robot's body
so adjacent sensor sweeps overlap slightly).

State machine:
  SWEEP_FORWARD  → move along current row until wall
  TURN_1         → turn 90° toward next row
  ADVANCE        → move one strip width
  TURN_2         → turn 90° back to sweep direction
  SWEEP_FORWARD  → …

When the robot has completed a configurable number of rows (or when
stopped by the user) it ends the mission.
"""

import math
import time

from .base import BaseAlgorithm

FORWARD_POWER    = 55
TURN_POWER       = 40
STRIP_WIDTH_CM   = 25   # spacing between parallel rows
MAX_ROWS         = 20   # stop after this many row transitions
ADVANCE_PAUSE    = 0.15 # seconds pause after each manoeuvre


class _State:
    SWEEP      = "sweep"
    TURN_1     = "turn_1"
    ADVANCE    = "advance"
    TURN_2     = "turn_2"
    DONE       = "done"


class SystematicExplore(BaseAlgorithm):

    NAME = "Systematic"
    DESCRIPTION = (
        "Boustrophedon (lawnmower) pattern: sweeps the area in parallel "
        "rows, guaranteeing full coverage of the reachable space."
    )

    def __init__(self, robot, threshold_cm: int = 10):
        super().__init__(robot, threshold_cm=threshold_cm)
        self._row = 0
        # Turn direction alternates: +1 = right, -1 = left
        self._turn_dir = 1

    def run(self):
        robot = self._robot
        state = _State.SWEEP
        self._row = 0

        with robot.state_lock:
            robot.state.status = "Systematic sweep…"

        while not self.should_stop() and state != _State.DONE:

            if state == _State.SWEEP:
                state = self._do_sweep(robot)

            elif state == _State.TURN_1:
                robot.turn_degrees(90 * self._turn_dir, TURN_POWER)
                time.sleep(ADVANCE_PAUSE)
                state = _State.ADVANCE if not self.should_stop() else _State.DONE

            elif state == _State.ADVANCE:
                # Move one strip width to reach the next row.
                ok = self._move_exact(robot, STRIP_WIDTH_CM)
                if not ok and not self.should_stop():
                    # Obstacle during advance — back up and skip this row
                    robot.move_backward(FORWARD_POWER)
                    time.sleep(0.3)
                    robot.stop_motors()
                    self._row += 1
                    if self._row >= MAX_ROWS:
                        state = _State.DONE
                        continue
                state = _State.TURN_2

            elif state == _State.TURN_2:
                robot.turn_degrees(90 * self._turn_dir, TURN_POWER)
                self._turn_dir *= -1   # flip for next row-end
                self._row += 1
                time.sleep(ADVANCE_PAUSE)
                with robot.state_lock:
                    robot.state.status = (
                        f"Systematic sweep – row {self._row}")
                if self._row >= MAX_ROWS:
                    state = _State.DONE
                else:
                    state = _State.SWEEP if not self.should_stop() else _State.DONE

        robot.stop_motors()
        with robot.state_lock:
            robot.state.status = (
                "Systematic mapping complete"
                if state == _State.DONE and not self.should_stop()
                else "Systematic mapping stopped"
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _do_sweep(self, robot) -> str:
        """Drive forward until obstacle or stop requested.  Returns next state."""
        robot.move_forward(FORWARD_POWER)
        while not self.should_stop():
            if self.check_and_log_obstacle():
                return _State.TURN_1
            time.sleep(0.05)
        return _State.DONE

    def _move_exact(self, robot, distance_cm: float) -> bool:
        """
        Move exactly `distance_cm` forward (using odometry).
        Returns True if completed without obstacle, False otherwise.
        """
        start_x, start_y, _ = robot.get_position()
        robot.move_forward(FORWARD_POWER)
        while not self.should_stop():
            if self.check_and_log_obstacle():
                return False
            cx, cy, _ = robot.get_position()
            if math.hypot(cx - start_x, cy - start_y) >= distance_cm:
                robot.stop_motors()
                return True
            time.sleep(0.05)
        return False
