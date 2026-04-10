"""
Map view – a tkinter Canvas that renders the robot's path and obstacles.

Coordinate convention:
  • Robot world: X right, Y up (standard maths)
  • Canvas: X right, Y down  → flip Y when drawing

Auto-scales: maintains a margin around the bounding box of all drawn
points and re-centres when the robot moves off-screen.
"""

import math
import tkinter as tk
from tkinter import ttk
from typing import List, Tuple

# Visual constants
PATH_COLOUR     = "#2979ff"   # blue
OBSTACLE_COLOUR = "#f44336"   # red
ROBOT_COLOUR    = "#4caf50"   # green
GRID_COLOUR     = "#e0e0e0"
BG_COLOUR       = "#fafafa"
ROBOT_RADIUS    = 6           # pixels
OBS_RADIUS      = 5
GRID_SPACING_CM = 50          # world-cm between grid lines
MARGIN_PX       = 40          # canvas edge margin


class MapView(ttk.LabelFrame):
    """Renders the explored map on a resizable canvas."""

    def __init__(self, parent, **kwargs):
        super().__init__(parent, text="Map", **kwargs)
        self._build()
        self._reset_state()

    # ------------------------------------------------------------------
    # Build
    # ------------------------------------------------------------------

    def _build(self):
        toolbar = ttk.Frame(self)
        toolbar.pack(side="top", fill="x", padx=4, pady=2)

        ttk.Button(toolbar, text="Clear map",
                   command=self.clear).pack(side="left", padx=2)
        ttk.Button(toolbar, text="Fit view",
                   command=self._fit_view).pack(side="left", padx=2)

        self._scale_var = tk.StringVar(value="auto")
        ttk.Label(toolbar, text="  Scale: 1 cm =").pack(side="left")
        self._px_per_cm_var = tk.DoubleVar(value=4.0)
        scale_spin = ttk.Spinbox(toolbar, from_=1, to=20,
                                 textvariable=self._px_per_cm_var,
                                 width=4, command=self._redraw)
        scale_spin.pack(side="left")
        ttk.Label(toolbar, text="px").pack(side="left")

        self._auto_fit_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(toolbar, text="Auto-fit",
                        variable=self._auto_fit_var).pack(side="left", padx=6)

        self._canvas = tk.Canvas(self, bg=BG_COLOUR,
                                 cursor="crosshair")
        self._canvas.pack(fill="both", expand=True, padx=4, pady=4)
        self._canvas.bind("<Configure>", lambda _e: self._redraw())

        # Status bar
        self._info_var = tk.StringVar(value="Robot at (0, 0)  heading 0°")
        ttk.Label(self, textvariable=self._info_var,
                  foreground="gray").pack(side="bottom", anchor="w",
                                         padx=6, pady=2)

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------

    def _reset_state(self):
        self._path: List[Tuple[float, float]] = []
        self._obstacles: List[Tuple[float, float]] = []
        self._robot_pos: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # x,y,hdeg
        # Canvas origin (world 0,0 in canvas pixels); initialised to centre
        self._origin_cx: float = 300.0
        self._origin_cy: float = 300.0

    def clear(self):
        self._reset_state()
        self._canvas.delete("all")

    # ------------------------------------------------------------------
    # Public update API (called from UI thread via after())
    # ------------------------------------------------------------------

    def update_map(self,
                   path: List[Tuple[float, float]],
                   obstacles: List[Tuple[float, float]],
                   robot_x: float, robot_y: float, heading_deg: float):
        self._path = list(path)
        self._obstacles = list(obstacles)
        self._robot_pos = (robot_x, robot_y, heading_deg)
        self._info_var.set(
            f"Robot at ({robot_x:.1f}, {robot_y:.1f}) cm  "
            f"heading {heading_deg:.0f}°  "
            f"path pts {len(path)}  obstacles {len(obstacles)}"
        )
        if self._auto_fit_var.get():
            self._fit_view(silent=True)
        self._redraw()

    # ------------------------------------------------------------------
    # Coordinate transforms
    # ------------------------------------------------------------------

    def _world_to_canvas(self, wx: float, wy: float) -> Tuple[float, float]:
        """Convert world (cm) to canvas (px)."""
        s = max(self._px_per_cm_var.get(), 0.1)
        cx = self._origin_cx + wx * s
        cy = self._origin_cy - wy * s   # Y-flip
        return cx, cy

    def _fit_view(self, silent: bool = False):
        """Adjust origin so all data is visible."""
        all_pts = list(self._path) + list(self._obstacles)
        all_pts.append((self._robot_pos[0], self._robot_pos[1]))
        if not all_pts:
            return

        xs = [p[0] for p in all_pts]
        ys = [p[1] for p in all_pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        cw = self._canvas.winfo_width()  or 600
        ch = self._canvas.winfo_height() or 600

        span_x = max_x - min_x or 1
        span_y = max_y - min_y or 1
        s = min(
            (cw - 2 * MARGIN_PX) / span_x,
            (ch - 2 * MARGIN_PX) / span_y,
            20.0
        )
        if not silent:
            self._px_per_cm_var.set(round(s, 2))

        self._origin_cx = MARGIN_PX + (cw - 2*MARGIN_PX) / 2 - (min_x + max_x) / 2 * s
        self._origin_cy = MARGIN_PX + (ch - 2*MARGIN_PX) / 2 + (min_y + max_y) / 2 * s

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------

    def _redraw(self):
        c = self._canvas
        c.delete("all")

        cw = c.winfo_width()  or 600
        ch = c.winfo_height() or 600

        self._draw_grid(cw, ch)
        self._draw_path()
        self._draw_obstacles()
        self._draw_robot()
        self._draw_legend()

    def _draw_grid(self, cw: int, ch: int):
        c = self._canvas
        s = max(self._px_per_cm_var.get(), 0.1)
        # Vertical lines
        x = self._origin_cx % (GRID_SPACING_CM * s)
        while x < cw:
            c.create_line(x, 0, x, ch, fill=GRID_COLOUR, width=1)
            x += GRID_SPACING_CM * s
        # Horizontal lines
        y = self._origin_cy % (GRID_SPACING_CM * s)
        while y < ch:
            c.create_line(0, y, cw, y, fill=GRID_COLOUR, width=1)
            y += GRID_SPACING_CM * s
        # Axes
        ox, oy = self._world_to_canvas(0, 0)
        c.create_line(ox, 0, ox, ch, fill="#bdbdbd", width=1, dash=(4, 4))
        c.create_line(0, oy, cw, oy, fill="#bdbdbd", width=1, dash=(4, 4))
        c.create_text(ox + 4, oy - 4, text="0,0", fill="#9e9e9e",
                      font=("Helvetica", 8))

    def _draw_path(self):
        if len(self._path) < 2:
            return
        c = self._canvas
        pts = [self._world_to_canvas(x, y) for x, y in self._path]
        flat = [coord for p in pts for coord in p]
        c.create_line(*flat, fill=PATH_COLOUR, width=2,
                      smooth=True, joinstyle="round", capstyle="round",
                      tags="path")

    def _draw_obstacles(self):
        c = self._canvas
        r = OBS_RADIUS
        for ox, oy in self._obstacles:
            cx, cy = self._world_to_canvas(ox, oy)
            c.create_oval(cx-r, cy-r, cx+r, cy+r,
                          fill=OBSTACLE_COLOUR, outline="",
                          tags="obstacle")

    def _draw_robot(self):
        rx, ry, hdeg = self._robot_pos
        cx, cy = self._world_to_canvas(rx, ry)
        r = ROBOT_RADIUS
        c = self._canvas
        c.create_oval(cx-r, cy-r, cx+r, cy+r,
                      fill=ROBOT_COLOUR, outline="white", width=2,
                      tags="robot")
        # Heading arrow
        h_rad = math.radians(hdeg)
        arrow_len = r + 8
        ax = cx + arrow_len * math.cos(h_rad)
        ay = cy - arrow_len * math.sin(h_rad)  # Y-flip
        c.create_line(cx, cy, ax, ay,
                      fill=ROBOT_COLOUR, width=2,
                      arrow="last", arrowshape=(8, 10, 3),
                      tags="robot")

    def _draw_legend(self):
        c = self._canvas
        x0, y0 = 8, 8
        items = [
            (PATH_COLOUR,     "Path"),
            (OBSTACLE_COLOUR, "Obstacle"),
            (ROBOT_COLOUR,    "Robot"),
        ]
        for i, (colour, label) in enumerate(items):
            y = y0 + i * 16
            c.create_rectangle(x0, y, x0+12, y+10,
                                fill=colour, outline="")
            c.create_text(x0+16, y+5, text=label, anchor="w",
                          font=("Helvetica", 9), fill="#424242")
