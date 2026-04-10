"""
Ultrasonic sensor management.

Supports one or two sensors.  When two sensors are active they alternate:
sensor-1 reads for SLOT_DURATION seconds, then sensor-2 reads for
SLOT_DURATION seconds, repeating.  This prevents cross-talk between the
40 kHz sound bursts.

Sensor port mapping:
  Port S4 = primary / front sensor (default)
  Port S1 = secondary sensor (default)
"""

import threading
import time
from typing import Callable, Optional

# Lazily imported so the module loads without hardware.
try:
    import nxt.sensor          # type: ignore
    import nxt.sensor.digital  # type: ignore
    _nxt_sensor = nxt.sensor
    _nxt_digital = nxt.sensor.digital
    _SENSOR_PORT = {
        "S1": nxt.sensor.Port.S1,
        "S2": nxt.sensor.Port.S2,
        "S3": nxt.sensor.Port.S3,
        "S4": nxt.sensor.Port.S4,
    }
except ImportError:
    _nxt_sensor = None
    _nxt_digital = None
    _SENSOR_PORT = {}

# Seconds each sensor is active before swapping (two-sensor mode only).
# Kept short (0.5 s) so neither sensor goes stale long enough for the
# robot to travel through the obstacle threshold at typical speeds.
SLOT_DURATION = 0.5
# Polling interval within a slot (seconds)
POLL_INTERVAL = 0.1
# Obstacle threshold (cm)
OBSTACLE_THRESHOLD_CM = 10
# NXT "no reading" sentinel value
NO_READING = 255


class SensorController:
    """
    Polls one or two NXT ultrasonic sensors and fires a callback
    whenever a reading is obtained.

    Callback signature:
        on_reading(sensor_id: int, distance_cm: int)
            sensor_id = 1 or 2
            distance_cm = 0-254 (255 = no echo / out of range)
    """

    def __init__(self, brick,
                 primary_port: str = "S4",
                 secondary_port: str = "S1",
                 num_sensors: int = 1,
                 on_reading: Optional[Callable[[int, int], None]] = None):
        self._brick = brick
        self._primary_port_name = primary_port
        self._secondary_port_name = secondary_port
        self._num_sensors = num_sensors
        self._on_reading = on_reading

        self._sensor1 = None
        self._sensor2 = None

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        # Most recent distances (thread-safe via GIL for simple int assignment)
        self.last_distance_1: int = NO_READING
        self.last_distance_2: int = NO_READING

    # ------------------------------------------------------------------
    # Setup
    # ------------------------------------------------------------------

    def setup(self):
        """Instantiate sensor objects."""
        if _nxt_digital is None:
            raise RuntimeError("nxt-python is not installed.")
        self._sensor1 = _nxt_digital.Ultrasonic(
            self._brick, _SENSOR_PORT[self._primary_port_name])
        if self._num_sensors == 2:
            self._sensor2 = _nxt_digital.Ultrasonic(
                self._brick, _SENSOR_PORT[self._secondary_port_name])

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start_scanning(self):
        """Begin background polling thread."""
        self._stop_event.clear()
        if self._num_sensors == 2:
            target = self._scan_loop_dual
        else:
            target = self._scan_loop_single
        self._thread = threading.Thread(target=target, daemon=True,
                                        name="SensorScanner")
        self._thread.start()

    def stop_scanning(self):
        """Signal the scan thread to stop and wait for it."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3.0)
            self._thread = None

    # ------------------------------------------------------------------
    # Scan loops
    # ------------------------------------------------------------------

    def _read_sensor(self, sensor, sensor_id: int):
        try:
            dist = sensor.get_sample()
        except Exception:
            dist = NO_READING
        if sensor_id == 1:
            self.last_distance_1 = dist
        else:
            self.last_distance_2 = dist
        if self._on_reading:
            self._on_reading(sensor_id, dist)

    def _scan_loop_single(self):
        while not self._stop_event.is_set():
            self._read_sensor(self._sensor1, 1)
            time.sleep(POLL_INTERVAL)

    def _scan_loop_dual(self):
        """Alternate between sensor-1 and sensor-2, one slot at a time."""
        if self._sensor1 is None or self._sensor2 is None:
            raise RuntimeError(
                "Both sensors must be set up before starting dual scan. "
                "Call setup() first.")
        while not self._stop_event.is_set():
            # --- Sensor 1 slot ---
            slot_end = time.monotonic() + SLOT_DURATION
            while time.monotonic() < slot_end and not self._stop_event.is_set():
                self._read_sensor(self._sensor1, 1)
                time.sleep(POLL_INTERVAL)

            if self._stop_event.is_set():
                break

            # --- Sensor 2 slot ---
            slot_end = time.monotonic() + SLOT_DURATION
            while time.monotonic() < slot_end and not self._stop_event.is_set():
                self._read_sensor(self._sensor2, 2)
                time.sleep(POLL_INTERVAL)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def obstacle_detected(self, threshold_cm: int = OBSTACLE_THRESHOLD_CM) -> bool:
        """True if either active sensor sees an obstacle within threshold."""
        d1 = self.last_distance_1
        d2 = self.last_distance_2 if self._num_sensors == 2 else NO_READING
        if d1 != NO_READING and d1 <= threshold_cm:
            return True
        if d2 != NO_READING and d2 <= threshold_cm:
            return True
        return False

    def closest_distance(self) -> int:
        """Return the smallest non-NO_READING distance across both sensors."""
        candidates = [self.last_distance_1]
        if self._num_sensors == 2:
            candidates.append(self.last_distance_2)
        valid = [d for d in candidates if d != NO_READING]
        return min(valid) if valid else NO_READING
