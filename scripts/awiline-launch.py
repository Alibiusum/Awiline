#!/usr/bin/env python3
"""Bundled CLI entry point for persistent product launch."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from launcher.product import main

if __name__ == '__main__':
    raise SystemExit(main())
