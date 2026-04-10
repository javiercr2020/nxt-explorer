"""
Main application window.

Layout:
  ┌──────────────────────────────────────────────────────┐
  │  Left sidebar              │  Map view (large)         │
  │  ┌────────────────────┐    │                           │
  │  │  ConnectionPanel   │    │                           │
  │  ├────────────────────┤    │                           │
  │  │  ControlPanel      │    │                           │
  │  └────────────────────┘    │                           │
  ├──────────────────────────────────────────────────────┤
  │  LogPanel (bottom)                                     │
  └──────────────────────────────────────────────────────┘
"""

import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional

from .connection_panel import ConnectionPanel
from .control_panel import ControlPanel
from .map_view import MapView
from .log_panel import LogPanel

from nxt_controller.connection import NXTConnection, ConnectionError
from nxt_controller.robot import Robot

from algorithms.random_explore import RandomExplore
from algorithms.no_revisit import NoRevisitExplore
from algorithms.systematic import SystematicExplore

_ALGO_CLASSES = {
    "RandomExplore":    RandomExplore,
    "NoRevisitExplore": NoRevisitExplore,
    "SystematicExplore":SystematicExplore,
}

UI_REFRESH_MS = 250   # how often the UI polls robot state


class NXTExplorerApp(tk.Tk):

    def __init__(self):
        super().__init__()
        self.title("NXT Explorer")
        self.minsize(900, 650)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._conn = NXTConnection()
        self._robot: Optional[Robot] = None
        self._algorithm = None
        self._last_log_text = ""

        self._build()
        self._start_ui_refresh()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build(self):
        # Main paned window (left sidebar | map)
        paned = ttk.PanedWindow(self, orient="horizontal")
        paned.pack(fill="both", expand=True, side="top")

        # Left sidebar
        sidebar = ttk.Frame(paned, width=240)
        sidebar.pack_propagate(False)
        paned.add(sidebar, weight=0)

        self._conn_panel = ConnectionPanel(
            sidebar,
            on_connect=self._on_connect,
            on_disconnect=self._on_disconnect,
            padding=4,
        )
        self._conn_panel.pack(fill="x", padx=4, pady=4)

        self._ctrl_panel = ControlPanel(
            sidebar,
            on_start=self._on_start,
            on_stop=self._on_stop,
            padding=4,
        )
        self._ctrl_panel.pack(fill="both", expand=True, padx=4, pady=4)

        # Map area
        self._map_view = MapView(paned, padding=4)
        paned.add(self._map_view, weight=1)

        # Log panel at the bottom
        self._log_panel = LogPanel(self, padding=4)
        self._log_panel.pack(fill="x", side="bottom", padx=4, pady=4)

    # ------------------------------------------------------------------
    # Connection callbacks
    # ------------------------------------------------------------------

    def _on_connect(self, method: str, name: str, host: str):
        self._conn_panel.set_connecting()
        # Run connection in a thread so the UI stays responsive
        threading.Thread(
            target=self._connect_worker,
            args=(method, name, host),
            daemon=True,
        ).start()

    def _connect_worker(self, method: str, name: str, host: str):
        try:
            self._conn.connect(method=method,
                               name=name or None,
                               host=host or None)
            self.after(0, self._on_connect_success, name or "NXT")
        except ConnectionError as exc:
            self.after(0, self._on_connect_failure, str(exc))

    def _on_connect_success(self, device_name: str):
        self._conn_panel.set_connected(device_name)
        self._ctrl_panel.set_connected(True)

    def _on_connect_failure(self, message: str):
        self._conn_panel.set_disconnected("Connection failed")
        messagebox.showerror("Connection failed", message)

    def _on_disconnect(self):
        if self._algorithm and self._algorithm.is_running:
            self._on_stop()
        if self._robot:
            self._robot.shutdown(save_log=True)
            self._robot = None
        try:
            self._conn.disconnect()
        except Exception:
            pass
        self._conn_panel.set_disconnected()
        self._ctrl_panel.set_connected(False)
        self._ctrl_panel.set_running(False)

    # ------------------------------------------------------------------
    # Algorithm start / stop
    # ------------------------------------------------------------------

    def _on_start(self):
        if not self._conn.is_connected:
            messagebox.showwarning("Not connected", "Connect to the NXT first.")
            return

        # Build Robot
        ctrl = self._ctrl_panel
        try:
            self._robot = Robot(
                connection=self._conn,
                left_port=ctrl.left_motor_port,
                right_port=ctrl.right_motor_port,
                wheel_diameter_cm=ctrl.wheel_diameter_cm,
                wheelbase_cm=ctrl.wheelbase_cm,
                primary_sensor_port=ctrl.primary_sensor_port,
                secondary_sensor_port=ctrl.secondary_sensor_port,
                num_sensors=ctrl.num_sensors,
            )
            self._robot.on_disconnect = self._on_nxt_disconnect
            self._robot.setup()
        except Exception as exc:
            messagebox.showerror("Setup error", str(exc))
            return

        self._log_panel.set_log_path(self._robot.logger.path)

        # Instantiate and start algorithm, passing the UI threshold
        algo_cls = _ALGO_CLASSES[ctrl.algorithm_class_name]
        self._algorithm = algo_cls(self._robot,
                                   threshold_cm=ctrl.obstacle_threshold_cm)
        self._algorithm.start()

        self._ctrl_panel.set_running(True)
        self._map_view.clear()

    def _on_stop(self):
        if self._algorithm:
            self._algorithm.stop()
            self._algorithm = None
        if self._robot:
            self._robot.shutdown(save_log=True)
            self._robot = None
        self._ctrl_panel.set_running(False)

    # ------------------------------------------------------------------
    # NXT disconnect mid-run
    # ------------------------------------------------------------------

    def _on_nxt_disconnect(self, message: str):
        """Called from robot thread when NXT drops."""
        self.after(0, self._handle_nxt_disconnect, message)

    def _handle_nxt_disconnect(self, message: str):
        self._on_stop()
        self._conn_panel.set_disconnected("NXT disconnected")
        self._ctrl_panel.set_connected(False)
        messagebox.showerror(
            "NXT Disconnected",
            f"Lost connection to NXT mid-run.\n\n{message}\n\n"
            "The log file has been saved."
        )

    # ------------------------------------------------------------------
    # Periodic UI refresh
    # ------------------------------------------------------------------

    def _start_ui_refresh(self):
        self._refresh_ui()

    def _refresh_ui(self):
        if self._robot:
            with self._robot.state_lock:
                state = self._robot.state
                path      = list(state.path)
                obstacles = list(state.obstacles)
                x, y, hdeg = state.x, state.y, state.heading_deg
                status    = state.status
                log_path  = state.log_path
                n_entries = state.log_entries
                error     = state.error

            self._map_view.update_map(path, obstacles, x, y, hdeg)
            self._ctrl_panel.set_status(status)

            # Update log panel
            if log_path:
                try:
                    if os.path.exists(log_path):
                        with open(log_path, "r", encoding="utf-8") as f:
                            content = f.read()
                        if content != self._last_log_text:
                            self._log_panel.append_lines(content, n_entries)
                            self._last_log_text = content
                except Exception:
                    pass

            if error:
                self._handle_nxt_disconnect(error)
                with self._robot.state_lock:
                    self._robot.state.error = None

        self.after(UI_REFRESH_MS, self._refresh_ui)

    # ------------------------------------------------------------------
    # Close
    # ------------------------------------------------------------------

    def _on_close(self):
        if self._algorithm and self._algorithm.is_running:
            if not messagebox.askyesno(
                "Quit", "An algorithm is running. Stop it and quit?"):
                return
        self._on_stop()
        try:
            self._conn.disconnect()
        except Exception:
            pass
        self.destroy()
