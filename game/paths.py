"""Resolve game files relative to the project directory."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
DOCS = ASSETS / "docs"
SAVE_PATH = ROOT / "saves" / "saves.json"


def documentation_path():
    """Find the first PDF by name or fall back to the original location."""
    for path in sorted(DOCS.glob("*"), key=lambda item: item.name.casefold()):
        if path.suffix.lower() == ".pdf" and path.is_file():
            return path
    return ROOT / "Documentation.pdf"
