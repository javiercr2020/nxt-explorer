"""
Connection panel – lets the user configure and establish the link to the NXT.
"""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Optional


class ConnectionPanel(ttk.LabelFrame):
    """
    Provides:
      • Method selector (Bluetooth / USB)
      • NXT device name entry
      • Optional Bluetooth host address field
      • Connect / Disconnect button
      • Status indicator label
    """

    def __init__(self, parent,
                 on_connect: Callable[[str, str, str], None],
                 on_disconnect: Callable[[], None],
                 **kwargs):
        super().__init__(parent, text="Connection", **kwargs)
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        self._connected = False
        self._build()

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def _build(self):
        pad = {"padx": 6, "pady": 3}

        # Method
        r = 0
        ttk.Label(self, text="Method:").grid(row=r, column=0, sticky="w", **pad)
        self._method_var = tk.StringVar(value="bluetooth")
        method_frame = ttk.Frame(self)
        method_frame.grid(row=r, column=1, sticky="w", **pad)
        ttk.Radiobutton(method_frame, text="Bluetooth",
                        variable=self._method_var, value="bluetooth",
                        command=self._on_method_change).pack(side="left")
        ttk.Radiobutton(method_frame, text="USB",
                        variable=self._method_var, value="usb",
                        command=self._on_method_change).pack(side="left", padx=4)

        # Device name
        r += 1
        ttk.Label(self, text="Device name:").grid(row=r, column=0, sticky="w", **pad)
        self._name_var = tk.StringVar(value="NXT")
        self._name_entry = ttk.Entry(self, textvariable=self._name_var, width=16)
        self._name_entry.grid(row=r, column=1, sticky="ew", **pad)

        # BT host (MAC / address)
        r += 1
        self._host_label = ttk.Label(self, text="BT address\n(optional):")
        self._host_label.grid(row=r, column=0, sticky="w", **pad)
        self._host_var = tk.StringVar()
        self._host_entry = ttk.Entry(self, textvariable=self._host_var, width=18)
        self._host_entry.grid(row=r, column=1, sticky="ew", **pad)

        # Connect button
        r += 1
        self._connect_btn = ttk.Button(self, text="Connect",
                                       command=self._toggle_connection)
        self._connect_btn.grid(row=r, column=0, columnspan=2,
                               sticky="ew", **pad)

        # Status
        r += 1
        self._status_var = tk.StringVar(value="Not connected")
        status_label = ttk.Label(self, textvariable=self._status_var,
                                 foreground="gray")
        status_label.grid(row=r, column=0, columnspan=2, sticky="w", **pad)
        self._status_label = status_label

        self.columnconfigure(1, weight=1)

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------

    def _on_method_change(self):
        is_bt = self._method_var.get() == "bluetooth"
        state = "normal" if is_bt else "disabled"
        self._host_label.configure(foreground="" if is_bt else "gray")
        self._host_entry.configure(state=state)

    def _toggle_connection(self):
        if self._connected:
            self._on_disconnect()
        else:
            method = self._method_var.get()
            name = self._name_var.get().strip()
            host = self._host_var.get().strip()
            self._on_connect(method, name, host)

    # ------------------------------------------------------------------
    # Public state updates (called by the app after connect/disconnect)
    # ------------------------------------------------------------------

    def set_connected(self, device_name: str = ""):
        self._connected = True
        self._connect_btn.configure(text="Disconnect", state="normal")
        self._status_var.set(f"Connected: {device_name}")
        self._status_label.configure(foreground="green")
        self._name_entry.configure(state="disabled")
        self._host_entry.configure(state="disabled")

    def set_disconnected(self, message: str = "Not connected"):
        self._connected = False
        self._connect_btn.configure(text="Connect", state="normal")
        self._status_var.set(message)
        self._status_label.configure(foreground="gray")
        self._name_entry.configure(state="normal")
        self._on_method_change()  # restore host field state

    def set_connecting(self):
        self._connect_btn.configure(text="Connecting…", state="disabled")
        self._status_var.set("Connecting…")
        self._status_label.configure(foreground="orange")
