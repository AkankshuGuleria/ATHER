"""Compare both saved scene files with the initial, independently recorded digests."""
from pathlib import Path
import hashlib
import json
import re

root = Path(__file__).resolve().parent
failed = False
try:
    references = json.loads((root / "references.json").read_bytes())
except (OSError, ValueError, RecursionError):
    raise SystemExit("Cannot read scene references. Extract a fresh packet.") from None
if (not isinstance(references, dict) or set(references) != {"Harbor", "Inlet"}
        or not all(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
                   for value in references.values())):
    raise SystemExit("Invalid scene references. Extract a fresh packet.")
for case, expected in references.items():
    path = root / case / "game/dock.tscn"
    digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"
    print(case, "matches" if expected == digest else "CHANGED", digest)
    failed |= expected != digest
raise SystemExit(int(failed))
