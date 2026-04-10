#!/usr/bin/env python3
"""
NXT Explorer – entry point.

Run with:
    python main.py

To run without hardware (simulation / UI test):
    python test_without_robot.py
"""

import sys

# Require Python 3.9+
if sys.version_info < (3, 9):
    print("Python 3.9 or newer is required.", file=sys.stderr)
    sys.exit(1)

from ui.app import NXTExplorerApp


def main():
    app = NXTExplorerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
