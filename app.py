#!/usr/bin/env python3
"""Qatra — blood donation coordination dashboard.

Run:  python3 app.py          (then open http://localhost:8000)
      python3 app.py 8080     (custom port)
"""

import sys

from qatra.web import run

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    run(port)
