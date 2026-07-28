"""Sync the official Prologic logo into base64 embedded module for PDF generation."""

from __future__ import annotations

import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "static" / "logo.png"
OUTPUT = ROOT / "assets" / "logo_embedded.py"


def main() -> None:
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Logo not found: {SOURCE}")

    encoded = base64.b64encode(SOURCE.read_bytes()).decode("ascii")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        '"""Embedded Prologic official logo (base64 PNG)."""\n\n'
        "from __future__ import annotations\n\n"
        "import base64\n\n"
        f'LOGO_BASE64 = """{encoded}"""\n\n\n'
        "def get_logo_bytes() -> bytes:\n"
        '    """Return decoded PNG bytes for PDF rendering."""\n'
        "    return base64.b64decode(LOGO_BASE64)\n",
        encoding="utf-8",
    )
    print(f"Wrote {OUTPUT} ({len(encoded)} base64 chars)")


if __name__ == "__main__":
    main()
