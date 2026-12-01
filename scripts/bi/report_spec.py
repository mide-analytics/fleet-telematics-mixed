"""Report spec used by build_report.py: the shared layout kit + the selected profile's six pages.

Canvas 1920 x 1080 (see report_kit.py). Pages: scripts/profiles/<profile>_report.py.
SYNTHETIC DATA - all companies are fictional.
"""
import importlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config as CFG  # noqa: E402
from report_kit import *  # noqa: F401,F403,E402

_PAGES_MODULE = importlib.import_module(f"profiles.{CFG.PROFILE_NAME}_report")
PAGES = _PAGES_MODULE.PAGES
FOOTER = _PAGES_MODULE.FOOTER
