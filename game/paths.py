"""Paths shared by the game, independent of where the player starts Python."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SAVE_PATH = ROOT / "saves" / "saves.json"
