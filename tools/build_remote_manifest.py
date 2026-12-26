import hashlib
import json
from datetime import date, timedelta
from pathlib import Path

GAMES = [
    ("kakuro", "kakuro"),
    ("takuzu", "takuzu"),
    ("hashi", "hashi"),
    ("sum1000", "sum1000"),
    ("arrange", "arrange"),
    ("numcross", "number_cross"),
    ("linked", "linked_sums"),
]

def content_hash(file: Path) -> str:
    """Changes whenever the puzzle does, so the app knows to download it again.

    Must match _hashOf in lib/shared/services/remote_puzzle_service.dart.
    Line endings are ignored because Git can change them on upload.
    """
    return hashlib.sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest()

def build_manifest(repo_root: Path) -> None:
    manifest = {"version": 1, "games": {}}
    # The app's calendar lets players open the last 30 days (historyDays in
    # daily_challenge_service.dart). One more covers every time zone.
    cutoff_date = (date.today() - timedelta(days=31)).isoformat()

    for game_key, folder in GAMES:
        game_dir = repo_root / folder
        packs = []
        if game_dir.exists():
            for json_file in sorted(game_dir.glob("*.json")):
                data = json.loads(json_file.read_text(encoding="utf-8"))
                packs.append({
                    "id": data["id"],
                    "title": data.get(
                        "title", json_file.stem.replace("_", " ").title()
                    ),
                    "difficulty": data.get("difficulty", "Medium").title(),
                    "gridSize": data.get("gridSize", "Remote"),
                    "path": f"{folder}/{json_file.name}",
                    "hash": content_hash(json_file),
                })

        dailies = {}
        daily_dir = game_dir / "daily"
        if daily_dir.exists():
            for json_file in sorted(daily_dir.glob("*.json")):
                # Expected filename format: YYYY-MM-DD.json
                date_key = json_file.stem
                if date_key < cutoff_date:
                    continue
                data = json.loads(json_file.read_text(encoding="utf-8"))
                dailies[date_key] = {
                    "path": f"{folder}/daily/{json_file.name}",
                    "hash": content_hash(json_file),
                    "label": data.get("difficultyLabel", "Daily Challenge"),
                }

        manifest["games"][game_key] = {
            "packs": packs,
            "daily": dailies,
        }

    out_file = repo_root / "manifest.json"
    out_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Built {out_file} (cutoff: {cutoff_date}) successfully!", flush=True)

if __name__ == "__main__":
    build_manifest(Path(__file__).resolve().parent.parent)