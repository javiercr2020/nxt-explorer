"""
Control panel – algorithm selection, robot parameters, start/stop.
"""

import tkinter as tk
from tkinter import ttk
from typing import Callable


# Map display name → algorithm class name (resolved in app.py)
ALGORITHM_OPTIONS = [
    ("1 – Random Exploration",    "RandomExplore"),
    ("2 – No-Revisit Random",     "NoRevisitExplore"),
    ("3 – Systematic (Lawnmower)","SystematicExplore"),
]


class ControlPanel(ttk.LabelFrame):
    """
    Provides:
      • Algorithm selector
      • Number-of-sensors selector (1 or 2)
      • Motor port selectors (left / right)
      • Sensor port selectors (primary / secondary)
      • Robot physical parameters (wheel Ø, wheelbase)
      • Start / Stop button
      • Live status line
    """

    def __init__(self, parent,
                 on_start: Callable[[], None],
                 on_stop: Callable[[], None],
                 **kwargs):
        super().__init__(parent, text="Control", **kwargs)
        self._on_start = on_start
        self._on_stop = on_stop
        self._running = False
        self._build()

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def _build(self):
        pad = {"padx": 6, "pady": 3}

        # ---- Algorithm ----
        r = 0
        ttk.Label(self, text="Algorithm:").grid(row=r, column=0, sticky="nw", **pad)
        self._algo_var = tk.StringVar(value=ALGORITHM_OPTIONS[0][1])
        algo_frame = ttk.Frame(self)
        algo_frame.grid(row=r, column=1, sticky="w", **pad)
        for label, value in ALGORITHM_OPTIONS:
            ttk.Radiobutton(algo_frame, text=label,
                            variable=self._algo_var, value=value
                            ).pack(anchor="w")

        # ---- Sensors ----
        r += 1
        ttk.Separator(self, orient="horizontal").grid(
            row=r, column=0, columnspan=3, sticky="ew", pady=4)

        r += 1
        ttk.Label(self, text="Ultrasonic\nsensors:").grid(
            row=r, column=0, sticky="nw", **pad)
        self._num_sensors_var = tk.IntVar(value=1)
        sens_frame = ttk.Frame(self)
        sens_frame.grid(row=r, column=1, sticky="w", **pad)
        for n in (1, 2):
            ttk.Radiobutton(sens_frame, text=f"{n} sensor{'s' if n==2 else ''}",
                            variable=self._num_sensors_var, value=n,
                            command=self._on_sensor_count_change
                            ).pack(anchor="w")

        # Sensor ports
        r += 1
        ttk.Label(self, text="Primary port:").grid(row=r, column=0, sticky="w", **pad)
        self._s1_port_var = tk.StringVar(value="S4")
        ttk.Combobox(self, textvariable=self._s1_port_var,
                     values=["S1","S2","S3","S4"], width=5, state="readonly"
                     ).grid(row=r, column=1, sticky="w", **pad)

        r += 1
        self._s2_lbl = ttk.Label(self, text="Secondary port:", foreground="gray")
        self._s2_lbl.grid(row=r, column=0, sticky="w", **pad)
        self._s2_port_var = tk.StringVar(value="S1")
        self._s2_combo = ttk.Combobox(self, textvariable=self._s2_port_var,
                                      values=["S1","S2","S3","S4"], width=5,
                                      state="disabled")
        self._s2_combo.grid(row=r, column=1, sticky="w", **pad)

        # ---- Motor ports ----
        r += 1
        ttk.Separator(self, orient="horizontal").grid(
            row=r, column=0, columnspan=3, sticky="ew", pady=4)

        r += 1
        ttk.Label(self, text="Left motor:").grid(row=r, column=0, sticky="w", **pad)
        self._left_port_var = tk.StringVar(value="A")
        ttk.Combobox(self, textvariable=self._left_port_var,
                     values=["A","B","C"], width=5, state="readonly"
                     ).grid(row=r, column=1, sticky="w", **pad)

        r += 1
        ttk.Label(self, text="Right motor:").grid(row=r, column=0, sticky="w", **pad)
        self._right_port_var = tk.StringVar(value="B")
        ttk.Combobox(self, textvariable=self._right_port_var,
                     values=["A","B","C"], width=5, state="readonly"
                     ).grid(row=r, column=1, sticky="w", **pad)

        # ---- Physical parameters ----
        r += 1
        ttk.Separator(self, orient="horizontal").grid(
            row=r, column=0, columnspan=3, sticky="ew", pady=4)

        r += 1
        ttk.Label(self, text="Wheel Ø (cm):").grid(row=r, column=0, sticky="w", **pad)
        self._wheel_d_var = tk.StringVar(value="5.6")
        ttk.Entry(self, textvariable=self._wheel_d_var, width=7
                  ).grid(row=r, column=1, sticky="w", **pad)

        r += 1
        ttk.Label(self, text="Wheelbase (cm):").grid(row=r, column=0, sticky="w", **pad)
        self._wheelbase_var = tk.StringVar(value="12.0")
        ttk.Entry(self, textvariable=self._wheelbase_var, width=7
                  ).grid(row=r, column=1, sticky="w", **pad)

        r += 1
        ttk.Label(self, text="Obstacle\nthreshold (cm):").grid(
            row=r, column=0, sticky="w", **pad)
        self._threshold_var = tk.StringVar(value="10")
        ttk.Entry(self, textvariable=self._threshold_var, width=7
                  ).grid(row=r, column=1, sticky="w", **pad)

        # ---- Start/Stop ----
        r += 1
        ttk.Separator(self, orient="horizontal").grid(
            row=r, column=0, columnspan=3, sticky="ew", pady=4)

        r += 1
        self._start_btn = ttk.Button(self, text="Start", command=self._toggle,
                                     state="disabled")
        self._start_btn.grid(row=r, column=0, columnspan=2,
                             sticky="ew", **pad)

        r += 1
        self._status_var = tk.StringVar(value="—")
        ttk.Label(self, textvariable=self._status_var,
                  foreground="gray", wraplength=200
                  ).grid(row=r, column=0, columnspan=2, sticky="w", **pad)

        self.columnconfigure(1, weight=1)

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------

    def _on_sensor_count_change(self):
        two = self._num_sensors_var.get() == 2
        self._s2_combo.configure(state="readonly" if two else "disabled")
        self._s2_lbl.configure(foreground="" if two else "gray")

    def _toggle(self):
        if self._running:
            self._on_stop()
        else:
            self._on_start()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_connected(self, yes: bool):
        self._start_btn.configure(state="normal" if yes else "disabled")

    def set_running(self, yes: bool):
        self._running = yes
        self._start_btn.configure(text="Stop" if yes else "Start")

    def set_status(self, text: str):
        self._status_var.set(text)

    # ---- Getters ----

    @property
    def algorithm_class_name(self) -> str:
        return self._algo_var.get()

    @property
    def num_sensors(self) -> int:
        return self._num_sensors_var.get()

    @property
    def primary_sensor_port(self) -> str:
        return self._s1_port_var.get()

    @property
    def secondary_sensor_port(self) -> str:
        return self._s2_port_var.get()

    @property
    def left_motor_port(self) -> str:
        return self._left_port_var.get()

    @property
    def right_motor_port(self) -> str:
        return self._right_port_var.get()

    @property
    def wheel_diameter_cm(self) -> float:
        try:
            v = float(self._wheel_d_var.get())
            if v <= 0:
                raise ValueError
            return v
        except ValueError:
            self._wheel_d_var.set("5.6")
            return 5.6

    @property
    def wheelbase_cm(self) -> float:
        try:
            v = float(self._wheelbase_var.get())
            if v <= 0:
                raise ValueError
            return v
        except ValueError:
            self._wheelbase_var.set("12.0")
            return 12.0

    @property
    def obstacle_threshold_cm(self) -> int:
        try:
            v = int(self._threshold_var.get())
            if v <= 0:
                raise ValueError
            return v
        except ValueError:
            self._threshold_var.set("10")
            return 10
