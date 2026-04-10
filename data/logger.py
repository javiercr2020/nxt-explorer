"""
Logs robot position, path, and obstacle data to a timestamped text file.
"""

import collections
import math
import os
import shutil
import threading
from datetime import datetime


class DataLogger:
    """
    Writes exploration data to ~/Documents/nxt_map_YYYYMMDD_HHMMSS.txt.

    File format (CSV-like, tab-separated):
      TIMESTAMP  TYPE  X  Y  HEADING_DEG  [DISTANCE_CM]
    Where TYPE is: POSITION | OBSTACLE
    """

    HEADER = "TIMESTAMP\tTYPE\tX_CM\tY_CM\tHEADING_DEG\tDISTANCE_CM\n"

    RECENT_LINES_MAX = 200

    def __init__(self):
        self._lock = threading.Lock()
        self._path: str = ""
        self._file = None
        self._entry_count = 0
        self._recent_lines: collections.deque = collections.deque(
            maxlen=self.RECENT_LINES_MAX)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> str:
        """Open a new log file; returns the path."""
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        docs = os.path.expanduser("~/Documents")
        os.makedirs(docs, exist_ok=True)
        self._path = os.path.join(docs, f"nxt_map_{ts}.txt")
        with self._lock:
            self._file = open(self._path, "w", encoding="utf-8")
            self._file.write(self.HEADER)
            self._file.flush()
            self._entry_count = 0
        return self._path

    def stop(self):
        """Flush and close the log file."""
        with self._lock:
            if self._file:
                self._file.flush()
                self._file.close()
                self._file = None

    # ------------------------------------------------------------------
    # Write helpers
    # ------------------------------------------------------------------

    def _write(self, entry_type: str, x: float, y: float,
               heading_deg: float, distance_cm: float = float("nan")):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        dist_str = f"{distance_cm:.1f}" if not math.isnan(distance_cm) else ""
        line = (
            f"{ts}\t{entry_type}\t{x:.2f}\t{y:.2f}\t"
            f"{heading_deg:.1f}\t{dist_str}\n"
        )
        with self._lock:
            if self._file:
                self._file.write(line)
                self._recent_lines.append(line)
                self._entry_count += 1
                if self._entry_count % 10 == 0:
                    self._file.flush()

    def log_position(self, x: float, y: float, heading_deg: float):
        """Record a robot position waypoint."""
        self._write("POSITION", x, y, heading_deg)

    def log_obstacle(self, x: float, y: float, heading_deg: float,
                     distance_cm: float):
        """Record a detected obstacle."""
        self._write("OBSTACLE", x, y, heading_deg, distance_cm)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------

    @property
    def path(self) -> str:
        return self._path

    @property
    def entry_count(self) -> int:
        with self._lock:
            return self._entry_count

    def export_to(self, dest_path: str):
        """Copy current log contents to dest_path."""
        with self._lock:
            if self._file:
                self._file.flush()
        if not self._path or not os.path.exists(self._path):
            raise FileNotFoundError("Log file not found.")
        shutil.copy2(self._path, dest_path)

    def recent_text(self) -> str:
        """Return the last RECENT_LINES_MAX log lines from memory (no disk I/O)."""
        with self._lock:
            return "".join(self._recent_lines)

    def read_all(self) -> str:
        """Return current file contents as a string (for UI preview)."""
        with self._lock:
            if self._file:
                self._file.flush()
        if not self._path or not os.path.exists(self._path):
            return ""
        with open(self._path, "r", encoding="utf-8") as f:
            return f.read()
