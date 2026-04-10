"""
Motor controller with differential-drive odometry.

Odometry maths (dead-reckoning):
  Given left/right wheel arc lengths dl and dr (cm):
    dc      = (dl + dr) / 2          # centre advance
    dtheta  = (dr - dl) / wheelbase  # heading change (radians)
    x      += dc * cos(heading + dtheta/2)
    y      += dc * sin(heading + dtheta/2)
    heading+= dtheta

Motor port assignment (configurable):
  Port A = left wheel
  Port B = right wheel
"""

import math
import threading
import time
from typing import Tuple

# Forward-declared so the module can be imported without hardware.
try:
    import nxt.motor as _nxt_motor  # type: ignore
    _NXT_MOTOR_PORT = {
        "A": _nxt_motor.Port.A,
        "B": _nxt_motor.Port.B,
        "C": _nxt_motor.Port.C,
    }
except ImportError:
    _nxt_motor = None
    _NXT_MOTOR_PORT = {}


class MotorController:
    """
    Controls two drive motors and maintains a dead-reckoning position estimate.

    All angles in radians internally; exposed as degrees to callers.
    """

    # Default robot physical parameters (NXT with standard large wheels)
    DEFAULT_WHEEL_DIAMETER_CM = 5.6    # cm
    DEFAULT_WHEELBASE_CM = 12.0        # cm between tyre centres

    def __init__(self, brick,
                 left_port: str = "A",
                 right_port: str = "B",
                 wheel_diameter_cm: float = DEFAULT_WHEEL_DIAMETER_CM,
                 wheelbase_cm: float = DEFAULT_WHEELBASE_CM):
        self._brick = brick
        self._left_port_name = left_port
        self._right_port_name = right_port

        self.wheel_diameter_cm = wheel_diameter_cm
        self.wheelbase_cm = wheelbase_cm
        self._cm_per_deg = (math.pi * wheel_diameter_cm) / 360.0

        # Odometry state (protected by lock)
        self._lock = threading.Lock()
        self._x = 0.0
        self._y = 0.0
        self._heading = 0.0  # radians

        # Last known encoder values (degrees of rotation)
        self._left_enc = 0
        self._right_enc = 0

        self._left_motor = None
        self._right_motor = None

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def setup(self):
        """Bind to motor objects and reset encoders."""
        if _nxt_motor is None:
            raise RuntimeError("nxt-python is not installed.")
        self._left_motor = _nxt_motor.Motor(
            self._brick, _NXT_MOTOR_PORT[self._left_port_name])
        self._right_motor = _nxt_motor.Motor(
            self._brick, _NXT_MOTOR_PORT[self._right_port_name])
        self._reset_encoders()

    def _reset_encoders(self):
        """Read and store current encoder values as the zero baseline."""
        lc = self._left_motor.get_tacho().tacho_count
        rc = self._right_motor.get_tacho().tacho_count
        with self._lock:
            self._left_enc = lc
            self._right_enc = rc

    # ------------------------------------------------------------------
    # Motion commands
    # ------------------------------------------------------------------

    def move_forward(self, power: int = 50):
        """Drive both motors forward."""
        self._left_motor.run(power=power)
        self._right_motor.run(power=power)

    def move_backward(self, power: int = 50):
        self._left_motor.run(power=-power)
        self._right_motor.run(power=-power)

    def turn_left(self, power: int = 40):
        """Spin in-place counter-clockwise."""
        self._left_motor.run(power=-power)
        self._right_motor.run(power=power)

    def turn_right(self, power: int = 40):
        """Spin in-place clockwise."""
        self._left_motor.run(power=power)
        self._right_motor.run(power=-power)

    def stop(self, brake: bool = True):
        """Halt both motors."""
        if brake:
            self._left_motor.brake()
            self._right_motor.brake()
        else:
            self._left_motor.idle()
            self._right_motor.idle()

    # ------------------------------------------------------------------
    # Odometry
    # ------------------------------------------------------------------

    def update_odometry(self):
        """
        Read encoders and integrate position.  Call this frequently
        (e.g. every 100 ms) from the robot control thread.
        """
        if self._left_motor is None or self._right_motor is None:
            return

        new_left = self._left_motor.get_tacho().tacho_count
        new_right = self._right_motor.get_tacho().tacho_count

        with self._lock:
            dl_deg = new_left - self._left_enc
            dr_deg = new_right - self._right_enc
            self._left_enc = new_left
            self._right_enc = new_right

            dl = dl_deg * self._cm_per_deg
            dr = dr_deg * self._cm_per_deg
            dc = (dl + dr) / 2.0
            dtheta = (dr - dl) / self.wheelbase_cm

            mid_heading = self._heading + dtheta / 2.0
            self._x += dc * math.cos(mid_heading)
            self._y += dc * math.sin(mid_heading)
            self._heading = (self._heading + dtheta) % (2 * math.pi)

    def reset_position(self):
        with self._lock:
            self._x = 0.0
            self._y = 0.0
            self._heading = 0.0
        if self._left_motor and self._right_motor:
            self._reset_encoders()

    def get_position(self) -> Tuple[float, float, float]:
        """Return (x_cm, y_cm, heading_degrees)."""
        with self._lock:
            return self._x, self._y, math.degrees(self._heading)

    def get_position_raw(self) -> Tuple[float, float, float]:
        """Return (x_cm, y_cm, heading_radians)."""
        with self._lock:
            return self._x, self._y, self._heading
