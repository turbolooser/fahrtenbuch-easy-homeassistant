"""Pruefsumme der ausgelieferten Integration je Version (versionsstand.json).

Warum: Home Assistant (Marketplace/HACS) bietet ein Update nur bei neuer Version im Manifest an. Am 14.12.2026
kam das neue Logo nie bei Thomas an, weil die Markenbilder ohne Versionssprung geaendert wurden. Der Test
`test_versionsstand` vergleicht darum die Pruefsumme aller ausgelieferten Dateien mit diesem Stand:
geaenderte Dateien bei gleicher Version = rot.

Nach jeder Aenderung an custom_components/: Version im Manifest hochzaehlen, Changelog (de/en), dann
    python3 tools/versionsstand.py schreiben
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
KOMPONENTE = WURZEL / "custom_components" / "fahrtenbuch_easy"
STAND = WURZEL / "versionsstand.json"


def pruefsumme() -> str:
    """SHA-256 ueber Pfad und Inhalt jeder ausgelieferten Datei; im Manifest ohne das Feld version."""
    h = hashlib.sha256()
    for datei in sorted(KOMPONENTE.rglob("*")):
        if not datei.is_file() or "__pycache__" in datei.parts or datei.suffix == ".pyc":
            continue
        inhalt = datei.read_bytes()
        if datei.name == "manifest.json" and datei.parent == KOMPONENTE:
            manifest = json.loads(inhalt)
            manifest.pop("version", None)
            inhalt = json.dumps(manifest, sort_keys=True).encode("utf-8")
        h.update(datei.relative_to(KOMPONENTE).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(inhalt).digest())
    return h.hexdigest()


def version() -> str:
    return json.loads((KOMPONENTE / "manifest.json").read_text(encoding="utf-8"))["version"]


def main() -> int:
    if sys.argv[1:] == ["schreiben"]:
        STAND.write_text(json.dumps({"version": version(), "sha256": pruefsumme()}, indent=2) + "\n", encoding="utf-8")
        print(f"versionsstand.json: {version()}")
        return 0
    print(json.dumps({"version": version(), "sha256": pruefsumme()}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
