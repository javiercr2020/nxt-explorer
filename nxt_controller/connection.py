"""
Manages the Bluetooth / USB connection to the NXT brick.

On macOS, pair the NXT via System Preferences → Bluetooth first.
The device typically appears as 'NXT' with a serial port under
/dev/tty.NXT-DevB (classic BT) or as a USB HID device.
"""

import threading
from typing import Optional

# nxt-python is imported lazily so the app can start without the hardware.
_nxt_available = False
try:
    import nxt.locator        # type: ignore
    import nxt.motor          # type: ignore
    import nxt.sensor         # type: ignore
    import nxt.sensor.digital # type: ignore
    _nxt_available = True
except ImportError:
    pass


class ConnectionError(Exception):
    pass


class NXTConnection:
    """
    Wraps the nxt-python brick handle with connect/disconnect lifecycle.

    Usage:
        conn = NXTConnection()
        conn.connect(method='bluetooth', name='NXT')
        brick = conn.brick
        conn.disconnect()
    """

    def __init__(self):
        self._brick = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def connect(self, method: str = "bluetooth", name: Optional[str] = None,
                host: Optional[str] = None):
        """
        Connect to the NXT brick.

        Args:
            method: 'bluetooth' or 'usb'
            name:   NXT name as set on the brick (e.g. 'NXT')
            host:   Bluetooth MAC/address to skip discovery (optional)
        """
        if not _nxt_available:
            raise ConnectionError(
                "nxt-python is not installed. "
                "Run: pip install nxt-python"
            )
        with self._lock:
            if self._brick is not None:
                return  # already connected

            try:
                if method == "usb":
                    brick = nxt.locator.find(name=name)
                else:
                    # Bluetooth: try with host first (faster), else discovery
                    kwargs = {}
                    if name:
                        kwargs["name"] = name
                    if host:
                        kwargs["host"] = host
                    brick = nxt.locator.find(**kwargs)

                self._brick = brick
            except Exception as exc:
                raise ConnectionError(
                    f"Could not connect to NXT ({method}): {exc}"
                ) from exc

    def disconnect(self):
        """Close the connection to the NXT brick."""
        with self._lock:
            if self._brick is not None:
                try:
                    self._brick.sock.close()
                except Exception:
                    pass
                self._brick = None

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._brick is not None

    @property
    def brick(self):
        with self._lock:
            if self._brick is None:
                raise ConnectionError("Not connected to NXT.")
            return self._brick

    @property
    def nxt_available(self) -> bool:
        return _nxt_available
