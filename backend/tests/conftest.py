"""Runs before any test. Tests must never send traces, even with a key in .env."""

import os

os.environ["NETRA_API_KEY"] = ""
