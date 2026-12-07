#!/usr/bin/env python3
"""Expose existing Awiline library routes and explicit Steam actions to the GUI."""
from pathlib import Path
import sys

# Discovery is deliberately read-only, including Python's import cache.
sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from launcher.library import main

if __name__ == '__main__':
    raise SystemExit(main())
