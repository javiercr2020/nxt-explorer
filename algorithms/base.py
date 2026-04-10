"""
Abstract base class for all exploration algorithms.

Each algorithm runs inside a dedicated thread (started by the UI layer).
It accesses the robot via the Robot façade and calls robot.shutdown()
or returns from run() when it wants to stop.
"""

import abc
import threading
import time
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from nxt_controller.robot import Robot

# How often the algorithm main loop should poll the stop flag (seconds)
LOOP_TICK = 0.05


class BaseAlgorithm(abc.ABC):
    """
    Subclass this and implement `run()`.

    The framework sets `self._stop` when the user presses Stop; your
    implementation should check `self.should_stop()` regularly and
    return when it is True.
    """

    NAME: str = "Base"
    DESCRIPTION: str = ""

    def __init__(self, robot: "Robot", threshold_cm: int = 10):
        self._robot = robot
        self._threshold_cm = threshold_cm
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    # ------------------------------------------------------------------
    # Public control interface
    # ------------------------------------------------------------------

    def start(self):
        """Launch the algorithm in a background thread."""
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run_wrapper, daemon=True, name=self.NAME)
        self._thread.start()

    def stop(self):
        """Signal the algorithm to stop and wait for it."""
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5.0)

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # ------------------------------------------------------------------
    # Helpers for subclasses
    # ------------------------------------------------------------------

    def should_stop(self) -> bool:
        return self._stop.is_set()

    def sleep(self, seconds: float):
        """Interruptible sleep: returns early if stop is requested."""
        self._stop.wait(timeout=seconds)

    def check_and_log_obstacle(self) -> bool:
        """
        If an obstacle is within the configured threshold, stop motors,
        log it, and return True.  Otherwise return False.
        """
        if self._robot.obstacle_ahead(self._threshold_cm):
            self._robot.stop_motors()
            self._robot.record_obstacle()
            return True
        return False

    # ------------------------------------------------------------------
    # Abstract interface
    # ------------------------------------------------------------------

    @abc.abstractmethod
    def run(self):
        """
        Implement the exploration logic here.
        Return (or check should_stop()) to exit gracefully.
        """

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _run_wrapper(self):
        try:
            self.run()
        except Exception as exc:
            import traceback
            traceback.print_exc()
            with self._robot.state_lock:
                self._robot.state.error = str(exc)
        finally:
            try:
                self._robot.stop_motors()
            except Exception:
                pass
            with self._robot.state_lock:
                self._robot.state.is_running = False
                self._robot.state.status = "Algorithm finished"
