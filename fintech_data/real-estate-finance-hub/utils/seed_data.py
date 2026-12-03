"""Seed / rebuild the real_estate_finance_hub catalog.

The realistic data is built by setup/01_build_data.py, which copies the property GL
star schema (ft_gl_detail + dims) into real_estate_finance_hub.finance, derives the app
tables from real GL data, and seeds the agent/scenario output tables.

Run from the project root:
    python setup/01_build_data.py        # local, uses CLI profile

This module exposes the same entry point for callers that prefer importing it.
"""
import os
import sys


def initialize_and_seed():
    setup_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "setup")
    sys.path.insert(0, setup_dir)
    import importlib
    mod = importlib.import_module("01_build_data")
    mod.main()


if __name__ == "__main__":
    initialize_and_seed()
