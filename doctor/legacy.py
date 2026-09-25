"""Lazy adapters: keep the validated research implementations available."""
from functools import lru_cache
import importlib.util
from pathlib import Path
import sys


@lru_cache(None)
def engine(version):
    path = Path(__file__).resolve().parents[1] / 'scripts' / ('awiline-doctor-v%s.py' % version)
    name = 'awiline_doctor_legacy_v%s' % version
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
