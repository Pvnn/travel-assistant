"""Where the ingestion scripts read and write their files."""

from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DATA = BACKEND / "data"
EXTRACTED = DATA / "extracted"  # one JSON file per hotel
SCRAPED = BACKEND.parent / "utilities" / "hptdc" / "data"
