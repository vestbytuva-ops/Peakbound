"""Finn spillfilene uavhengig av arbeidsmappen."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SAVE_PATH = ROOT / "saves" / "saves.json"
