"""Find files from the game folder, wherever the game starts."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
DOCS = ASSETS / "docs"
SAVE_PATH = ROOT / "saves" / "saves.json"


def documentation_path() -> Path:
    """Use the first PDF in assets/docs, then try Documentation.pdf."""
    for path in sorted(DOCS.glob("*"), key=lambda item: item.name.casefold()):
        if path.suffix.lower() == ".pdf" and path.is_file():
            return path
    return ROOT / "Documentation.pdf"
