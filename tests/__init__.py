# -*- coding: utf-8 -*-
"""Test package for trae2api-hub.

Importing any test module makes the repository root importable, so the
suite runs the same way from tests/ as it did from the repository root
(python -m unittest discover -s tests -t .).
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

