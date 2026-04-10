"""
Simulation mode – runs the full application UI with a mocked NXT.

Usage:
    python test_without_robot.py

A virtual robot moves inside a rectangular room (300 × 200 cm) with
two extra obstacle boxes.  The ultrasonic sensor returns the distance
to the nearest wall in the robot's heading direction.  Motor encoder
counts are simulated based on the commanded power and elapsed time.

No real hardware is required.
"""

import math
import random
import sys
import types
import time
import threading

# ---------------------------------------------------------------------------
# Build a fake `nxt` package before any app module imports it
# ---------------------------------------------------------------------------

def _build_mock_nxt():
    """Inject a minimal nxt package into sys.modules."""

    # ---- nxt (top) ----
    nxt_mod = types.ModuleType("nxt")
    sys.modules["nxt"] = nxt_mod

    # ---- nxt.motor ----
    motor_mod = types.ModuleType("nxt.motor")
    nxt_mod.motor = motor_mod

    class _Port:
        A = "A"; B = "B"; C = "C"
    motor_mod.Port = _Port

    class _TachoInfo:
        def __init__(self, count):
            self.tacho_count = count
            self.block_tacho_count = count
            self.rotation_count = count // 360

    class FakeMotor:
        """Simulates a single NXT motor with encoder tracking."""

        _POWER_TO_DEG_PER_S = 1.8   # degrees per second per unit power

        def __init__(self, brick, port):
            self._brick = brick
            self._port = port
            self._power = 0
            self._count = 0.0
            self._last_update = time.monotonic()
            self._lock = threading.Lock()
            brick._register_motor(port, self)

        def _tick(self):
            now = time.monotonic()
            with self._lock:
                dt = now - self._last_update
                self._count += self._power * self._POWER_TO_DEG_PER_S * dt
                self._last_update = now

        def run(self, power: int = 50):
            self._tick()
            with self._lock:
                self._power = power
                self._last_update = time.monotonic()

        def idle(self):
            self._tick()
            with self._lock:
                self._power = 0

        def brake(self):
            self.idle()

        def get_tacho(self):
            self._tick()
            with self._lock:
                return _TachoInfo(int(self._count))

    motor_mod.Motor = FakeMotor

    # ---- nxt.sensor ----
    sensor_mod = types.ModuleType("nxt.sensor")
    nxt_mod.sensor = sensor_mod
    sys.modules["nxt.sensor"] = sensor_mod

    class _SPort:
        S1 = "S1"; S2 = "S2"; S3 = "S3"; S4 = "S4"
    sensor_mod.Port = _SPort

    # ---- nxt.sensor.digital ----
    digital_mod = types.ModuleType("nxt.sensor.digital")
    sensor_mod.digital = digital_mod
    sys.modules["nxt.sensor.digital"] = digital_mod

    class FakeUltrasonic:
        """
        Returns the distance to the nearest wall or obstacle in the
        simulated room, measured along the robot's current heading.
        """
        NO_READING = 255

        def __init__(self, brick, port):
            self._brick = brick
            self._port = port
            brick._register_sensor(port, self)

        def get_sample(self) -> int:
            return self._brick.get_distance(self._port)

    digital_mod.Ultrasonic = FakeUltrasonic

    # ---- nxt.locator ----
    locator_mod = types.ModuleType("nxt.locator")
    nxt_mod.locator = locator_mod
    sys.modules["nxt.locator"] = locator_mod

    # ---- Fake Brick ----
    class FakeBrick:
        """
        Holds the simulated room and maintains robot pose by reading
        its own motor encoders.
        """
        # Room walls (min_x, min_y, max_x, max_y) in cm
        ROOM = (0, 0, 300, 200)
        # Extra rectangular obstacles [(x1,y1,x2,y2), ...]
        OBSTACLES = [
            (80,  60, 120,  80),
            (180, 100, 220, 130),
        ]
        WHEEL_DIAMETER = 5.6
        WHEELBASE      = 12.0
        CM_PER_DEG     = (math.pi * WHEEL_DIAMETER) / 360.0

        def __init__(self):
            self._motors: dict = {}
            self._sensors: dict = {}
            self._x   = 30.0   # start position
            self._y   = 30.0
            self._hdg = 0.0    # radians
            self._left_enc  = 0
            self._right_enc = 0

            # fake socket so disconnect() doesn't crash
            self.sock = types.SimpleNamespace(close=lambda: None)

            # Background pose-update thread
            self._stop = threading.Event()
            self._lock = threading.Lock()
            t = threading.Thread(target=self._pose_loop, daemon=True)
            t.start()

        def _register_motor(self, port, motor):
            with self._lock:
                self._motors[port] = motor

        def _register_sensor(self, port, sensor):
            with self._lock:
                self._sensors[port] = sensor

        def _pose_loop(self):
            """Integrate motor encoder counts into robot pose."""
            while not self._stop.is_set():
                time.sleep(0.05)
                # Snapshot motor references under lock, then release before
                # calling get_tacho() so we don't hold the lock during I/O.
                with self._lock:
                    left_m  = self._motors.get("A")
                    right_m = self._motors.get("B")
                if left_m is None or right_m is None:
                    continue

                lc = left_m.get_tacho().tacho_count
                rc = right_m.get_tacho().tacho_count

                with self._lock:
                    dl = (lc - self._left_enc)  * self.CM_PER_DEG
                    dr = (rc - self._right_enc) * self.CM_PER_DEG
                    self._left_enc  = lc
                    self._right_enc = rc

                    dc     = (dl + dr) / 2.0
                    dtheta = (dr - dl) / self.WHEELBASE
                    mid    = self._hdg + dtheta / 2.0
                    nx = self._x + dc * math.cos(mid)
                    ny = self._y + dc * math.sin(mid)
                    nh = self._hdg + dtheta

                    # Clamp to room
                    rm = self.ROOM
                    nx = max(rm[0] + 5, min(rm[2] - 5, nx))
                    ny = max(rm[1] + 5, min(rm[3] - 5,       ny))
                    self._x = nx
                    self._y = ny
                    self._hdg = nh % (2 * math.pi)

        def get_distance(self, port) -> int:
            """Cast a ray from current position along heading."""
            with self._lock:
                x, y, hdg = self._x, self._y, self._hdg

            # Sensor S1 → offset heading by 90° (side sensor)
            if port == "S1":
                hdg = (hdg + math.pi / 2) % (2 * math.pi)

            dist = self._ray_cast(x, y, hdg)
            # Add small noise
            dist += random.uniform(-0.5, 0.5)
            return max(1, min(254, int(dist)))

        def _ray_cast(self, ox: float, oy: float, angle: float) -> float:
            dx = math.cos(angle)
            dy = math.sin(angle)
            min_t = 255.0

            # Room walls
            rm = self.ROOM
            walls = [
                # ((x1,y1),(x2,y2))
                ((rm[0], rm[1]), (rm[2], rm[1])),  # bottom
                ((rm[2], rm[1]), (rm[2], rm[3])),  # right
                ((rm[2], rm[3]), (rm[0], rm[3])),  # top
                ((rm[0], rm[3]), (rm[0], rm[1])),  # left
            ]
            for obs in self.OBSTACLES:
                x1,y1,x2,y2 = obs
                walls += [
                    ((x1,y1),(x2,y1)),
                    ((x2,y1),(x2,y2)),
                    ((x2,y2),(x1,y2)),
                    ((x1,y2),(x1,y1)),
                ]

            for (wx1,wy1),(wx2,wy2) in walls:
                t = _ray_segment_intersect(ox, oy, dx, dy, wx1, wy1, wx2, wy2)
                if t is not None and 0 < t < min_t:
                    min_t = t

            return min_t

    def _fake_find(**kwargs):
        return FakeBrick()

    locator_mod.find = _fake_find

    return FakeBrick


def _ray_segment_intersect(ox, oy, dx, dy, x1, y1, x2, y2):
    """
    Ray–segment intersection.  Returns distance t along ray, or None.
    """
    sx = x2 - x1
    sy = y2 - y1
    denom = dx * sy - dy * sx
    if abs(denom) < 1e-10:
        return None
    t = ((x1 - ox) * sy - (y1 - oy) * sx) / denom
    u = ((x1 - ox) * dy - (y1 - oy) * dx) / denom
    if t > 0 and 0 <= u <= 1:
        return t
    return None


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    _build_mock_nxt()

    # Now import and launch the real app
    from ui.app import NXTExplorerApp

    print("Running in simulation mode (no real NXT required).")
    print("Use the Connect button (any name/address works).")
    app = NXTExplorerApp()
    app.title("NXT Explorer  [SIMULATION]")
    app.mainloop()
