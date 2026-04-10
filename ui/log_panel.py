"""
Log panel – shows the last N lines of the data log file and lets
the user download (save) it to a chosen location.
"""

import os
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from typing import Optional


MAX_DISPLAY_LINES = 200  # keep UI responsive


class LogPanel(ttk.LabelFrame):
    """
    Scrolling text widget showing recent log entries.
    Includes a Download button and an entry-count label.
    """

    def __init__(self, parent, **kwargs):
        super().__init__(parent, text="Log", **kwargs)
        self._log_path: Optional[str] = None
        self._build()

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def _build(self):
        toolbar = ttk.Frame(self)
        toolbar.pack(side="top", fill="x", padx=4, pady=2)

        self._count_var = tk.StringVar(value="0 entries")
        ttk.Label(toolbar, textvariable=self._count_var).pack(side="left")

        ttk.Button(toolbar, text="Download log",
                   command=self._download).pack(side="right", padx=2)
        ttk.Button(toolbar, text="Clear display",
                   command=self._clear_display).pack(side="right", padx=2)

        self._path_var = tk.StringVar(value="No log file yet")
        ttk.Label(self, textvariable=self._path_var,
                  foreground="gray", font=("Helvetica", 9)
                  ).pack(side="top", anchor="w", padx=6)

        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, padx=4, pady=4)

        self._text = tk.Text(frame, height=10, wrap="none",
                             font=("Menlo", 9), state="disabled",
                             background="#1e1e1e", foreground="#d4d4d4",
                             insertbackground="white",
                             selectbackground="#264f78")
        vsb = ttk.Scrollbar(frame, orient="vertical",
                            command=self._text.yview)
        hsb = ttk.Scrollbar(frame, orient="horizontal",
                            command=self._text.xview)
        self._text.configure(yscrollcommand=vsb.set,
                             xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        self._text.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_log_path(self, path: str):
        self._log_path = path
        short = os.path.basename(path) if path else "—"
        self._path_var.set(f"File: {short}")

    def append_lines(self, new_text: str, entry_count: int):
        """Append new log text (only the tail) and update the count."""
        self._count_var.set(f"{entry_count} entries")
        if not new_text:
            return

        lines = new_text.splitlines(keepends=True)
        tail = "".join(lines[-MAX_DISPLAY_LINES:])

        self._text.configure(state="normal")
        self._text.delete("1.0", "end")
        self._text.insert("end", tail)
        self._text.configure(state="disabled")
        self._text.see("end")

    def _clear_display(self):
        self._text.configure(state="normal")
        self._text.delete("1.0", "end")
        self._text.configure(state="disabled")

    # ------------------------------------------------------------------
    # Download
    # ------------------------------------------------------------------

    def _download(self):
        if not self._log_path or not os.path.exists(self._log_path):
            messagebox.showwarning("No log", "No log file is available yet.")
            return

        dest = filedialog.asksaveasfilename(
            title="Save log file",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialfile=os.path.basename(self._log_path),
        )
        if not dest:
            return

        try:
            shutil.copy2(self._log_path, dest)
            messagebox.showinfo("Saved", f"Log saved to:\n{dest}")
        except Exception as exc:
            messagebox.showerror("Error", f"Could not save log:\n{exc}")
