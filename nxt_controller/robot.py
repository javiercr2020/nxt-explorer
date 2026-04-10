"""
High-level Robot façade.

Coordinates the MotorController and SensorController, owns the shared
RobotState that algorithms and the UI read.
"""

import math
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

from .connection import NXTConnection
from .motors import MotorController
from .sensors import SensorController, OBSTACLE_THRESHOLD_CM, NO_READING
from data.logger import DataLogger

MAX_PATH_POINTS = 5000  # cap to prevent unbounded memory growth


# ---------------------------------------------------------------------------
# Shared state (read by UI thread, written by robot thread)
# ---------------------------------------------------------------------------

@dataclass
class RobotState:
    x: float = 0.0                  # cm
    y: float = 0.0                  # cm
    heading_deg: float = 0.0        # degrees
    is_moving: bool = False
    is_running: bool = False        # algorithm running
    obstacles: List[Tuple[float, float]] = field(default_factory=list)
    path: List[Tuple[float, float]] = field(default_factory=list)
    status: str = "Idle"
    error: Optional[str] = None
    log_path: str = ""
    log_entries: int = 0


# ---------------------------------------------------------------------------
# Robot
# ---------------------------------------------------------------------------

class Robot:
    """
    High-level robot interface used by exploration algorithms.

    All NXT calls happen on the calling thread (the algorithm thread).
    A separate odometry-update loop runs as a daemon thread.
    The shared `state` object is updated under `state_lock`.
    """

    ODOMETRY_INTERVAL = 0.05   # seconds between encoder reads
    LOG_POSITION_EVERY = 0.5   # seconds between position log writes

    def __init__(self,
                 connection: NXTConnection,
                 left_port: str = "A",
                 right_port: str = "B",
                 wheel_diameter_cm: float = MotorController.DEFAULT_WHEEL_DIAMETER_CM,
                 wheelbase_cm: float = MotorController.DEFAULT_WHEELBASE_CM,
                 primary_sensor_port: str = "S4",
                 secondary_sensor_port: str = "S1",
                 num_sensors: int = 1):

        self._conn = connection
        brick = connection.brick

        self.motors = MotorController(
            brick,
            left_port=left_port,
            right_port=right_port,
            wheel_diameter_cm=wheel_diameter_cm,
            wheelbase_cm=wheelbase_cm,
        )
        self.sensors = SensorController(
            brick,
            primary_port=primary_sensor_port,
            secondary_port=secondary_sensor_port,
            num_sensors=num_sensors,
        )
        self.logger = DataLogger()

        self.state = RobotState()
        self.state_lock = threading.Lock()

        self._odo_thread: Optional[threading.Thread] = None
        self._odo_stop = threading.Event()
        self._last_log_position_time = 0.0

        # Disconnect callback for error handling
        self.on_disconnect: Optional[Callable[[str], None]] = None

    # ------------------------------------------------------------------
    # Setup / teardown
    # ------------------------------------------------------------------

    def setup(self):
        """Initialise hardware and start background tasks."""
        self.motors.setup()
        self.motors.reset_position()
        self.sensors.setup()
        self.sensors.start_scanning()

        log_path = self.logger.start()
        with self.state_lock:
            self.state.log_path = log_path
            self.state.obstacles.clear()
            self.state.path.clear()

        self._odo_stop.clear()
        self._odo_thread = threading.Thread(
            target=self._odometry_loop, daemon=True, name="OdometryLoop")
        self._odo_thread.start()

        with self.state_lock:
            self.state.is_running = True
            self.state.status = "Ready"

    def shutdown(self, save_log: bool = True):
        """Stop everything cleanly."""
        # Stop motors first
        try:
            self.motors.stop(brake=True)
        except Exception:
            pass

        # Stop sensor scan
        self.sensors.stop_scanning()

        # Stop odometry thread
        self._odo_stop.set()
        if self._odo_thread:
            self._odo_thread.join(timeout=2.0)

        if save_log:
            self.logger.stop()

        with self.state_lock:
            self.state.is_moving = False
            self.state.is_running = False
            self.state.status = "Stopped"

    # ------------------------------------------------------------------
    # Motion helpers used by algorithms
    # ------------------------------------------------------------------

    def move_forward(self, power: int = 50):
        self.motors.move_forward(power)
        with self.state_lock:
            self.state.is_moving = True
            self.state.status = "Moving forward"

    def move_backward(self, power: int = 50):
        self.motors.move_backward(power)
        with self.state_lock:
            self.state.is_moving = True
            self.state.status = "Moving backward"

    def stop_motors(self):
        self.motors.stop(brake=True)
        with self.state_lock:
            self.state.is_moving = False

    def turn_degrees(self, degrees: float, power: int = 40,
                     timeout_s: float = 5.0):
        """
        Rotate approximately `degrees` degrees in-place using encoder
        feedback (closed-loop).  Positive = right, negative = left.
        Falls back to a time-based estimate if encoders aren't moving.
        """
        _, _, start_hdeg = self.motors.get_position()
        target_hdeg = abs(degrees)

        if degrees > 0:
            self.motors.turn_right(power)
        else:
            self.motors.turn_left(power)

        with self.state_lock:
            self.state.status = "Turning right" if degrees > 0 else "Turning left"

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.motors.update_odometry()
            _, _, cur_hdeg = self.motors.get_position()
            turned = abs(cur_hdeg - start_hdeg)
            # Handle wraparound (e.g. 350 -> 10 = 20 degrees, not 340)
            if turned > 180:
                turned = 360 - turned
            if turned >= target_hdeg:
                break
            time.sleep(0.02)

        self.motors.stop()

    # ------------------------------------------------------------------
    # Sensor / state accessors
    # ------------------------------------------------------------------

    def obstacle_ahead(self, threshold_cm: int = OBSTACLE_THRESHOLD_CM) -> bool:
        return self.sensors.obstacle_detected(threshold_cm)

    def get_position(self) -> Tuple[float, float, float]:
        """Return (x, y, heading_degrees) thread-safely."""
        return self.motors.get_position()

    def record_obstacle(self):
        """Log current position as an obstacle encounter."""
        x, y, hdeg = self.motors.get_position()
        dist = self.sensors.closest_distance()
        self.logger.log_obstacle(x, y, hdeg, dist)
        with self.state_lock:
            self.state.obstacles.append((x, y))
            self.state.log_entries = self.logger.entry_count

    # ------------------------------------------------------------------
    # Internal loops
    # ------------------------------------------------------------------

    def _odometry_loop(self):
        """Continuously integrates encoder ticks into the position estimate."""
        while not self._odo_stop.is_set():
            try:
                self.motors.update_odometry()
                x, y, hdeg = self.motors.get_position()

                now = time.monotonic()
                if now - self._last_log_position_time >= self.LOG_POSITION_EVERY:
                    self.logger.log_position(x, y, hdeg)
                    self._last_log_position_time = now

                with self.state_lock:
                    self.state.x = x
                    self.state.y = y
                    self.state.heading_deg = hdeg
                    self.state.log_entries = self.logger.entry_count
                    # Record path point (downsample + cap size)
                    if (not self.state.path or
                            _dist2(self.state.path[-1], (x, y)) >= 2.0):
                        self.state.path.append((x, y))
                        if len(self.state.path) > MAX_PATH_POINTS:
                            # Keep every other point to halve the list
                            self.state.path = self.state.path[::2]

            except Exception as exc:
                # NXT communication error → signal disconnect
                with self.state_lock:
                    self.state.error = f"NXT error: {exc}"
                    self.state.status = "Disconnected"
                if self.on_disconnect:
                    self.on_disconnect(str(exc))
                break

            time.sleep(self.ODOMETRY_INTERVAL)


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def _dist2(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])
