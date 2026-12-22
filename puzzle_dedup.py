import hashlib
import json
from pathlib import Path


def puzzle_fingerprint(puzzle_data: dict) -> str:
    """Canonical SHA-256 hash of a puzzle's board/clues (ignoring `id`)."""
    canonical = {k: v for k, v in puzzle_data.items() if k != "id"}
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_existing_fingerprints(folders: list[Path]) -> set[str]:
    """Loads SHA-256 hashes of every existing puzzle in `folders`."""
    seen: set[str] = set()
    for folder in folders:
        if not folder.exists():
            continue
        for json_file in folder.rglob("*.json"):
            if json_file.name == "manifest.json":
                continue
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                seen.add(puzzle_fingerprint(data))
            except Exception:
                pass
    return seen


def generate_unique(seen_hashes: set[str], factory_fn, *args, **kwargs) -> dict:
    """Calls `factory_fn(*args, **kwargs)` until a non-duplicate puzzle is produced."""
    while True:
        candidate = factory_fn(*args, **kwargs)
        fp = puzzle_fingerprint(candidate)
        if fp not in seen_hashes:
            seen_hashes.add(fp)
            return candidate