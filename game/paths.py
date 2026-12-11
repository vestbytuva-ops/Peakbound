"""Resolve game files relative to the project directory."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
DOCUMENTATION_PATH = ROOT / "Documentation.pdf"
SAVE_PATH = ROOT / "saves" / "saves.json"
