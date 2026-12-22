import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

from generate_arrange import generate_arrange_puzzle
from generate_hashi import generate_hashi_puzzle
from generate_kakuro import generate_kakuro_puzzle
from generate_linked_sums import generate_linked_sums_puzzle
from generate_number_cross import generate_number_cross_puzzle
from generate_sum1000 import generate_sum1000_puzzle
from generate_takuzu import generate_takuzu_puzzle
from puzzle_dedup import load_existing_fingerprints, puzzle_fingerprint

BUNDLED_MAX_INDEX = 30
ADD_COUNT = int(os.environ.get("ADD_COUNT", "10"))
DAYS_AHEAD = int(os.environ.get("DAYS_AHEAD", "14"))

# Gulf-week scaling (Python weekday(): Mon=0 .. Sun=6):
# Sun & Mon = Easy | Tue & Wed = Medium | Thu & Sat = Hard | Fri = Expert
GULF_WEEK_LABELS = {
    6: ("daily_easy", "Sunday Easy"),
    0: ("daily_easy", "Monday Easy"),
    1: ("daily_med", "Tuesday Medium"),
    2: ("daily_med", "Wednesday Medium"),
    3: ("daily_hard", "Thursday Hard"),
    4: ("daily_expert", "Friday Expert"),
    5: ("daily_hard", "Saturday Hard"),
}

def next_start_index(folder: Path, diff_prefix: str) -> int:
    """Finds the next puzzle index after BUNDLED_MAX_INDEX (e.g., 31, 41, 51...)."""
    highest = BUNDLED_MAX_INDEX
    pattern = re.compile(rf"^{re.escape(diff_prefix)}_(\d+)\.json$")
    if folder.exists():
        for file in folder.glob(f"{diff_prefix}_*.json"):
            m = pattern.match(file.name)
            if m:
                idx = int(m.group(1))
                if idx > highest:
                    highest = idx
    return highest + 1

def generate_batch_for_tier(
    out_dir: Path,
    id_prefix: str,
    file_prefix: str,
    difficulty_label: str,
    grid_size_label: str,
    seen_hashes: set[str],
    make_fn,
) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    start_idx = next_start_index(out_dir, file_prefix)
    created = 0

    for idx in range(start_idx, start_idx + ADD_COUNT):
        padded = f"{idx:02d}"
        puzzle_id = f"{id_prefix}_{padded}"
        file_path = out_dir / f"{file_prefix}_{padded}.json"

        while True:
            candidate = make_fn(puzzle_id)
            candidate["title"] = f"Puzzle {idx}"
            candidate["difficulty"] = difficulty_label
            candidate["gridSize"] = grid_size_label

            fp = puzzle_fingerprint(candidate)
            if fp not in seen_hashes:
                seen_hashes.add(fp)
                file_path.write_text(
                    json.dumps(candidate, indent=2), encoding="utf-8"
                )
                created += 1
                print(
                    f"Published {file_path} ({difficulty_label} · {grid_size_label})",
                    flush=True,
                )
                break

    return created

def generate_daily_batch(
    daily_dir: Path,
    id_prefix: str,
    seen_hashes: set[str],
    tier_factories: dict,
    days_ahead: int = DAYS_AHEAD,
) -> int:
    """Generates `YYYY-MM-DD.json` daily puzzles for the next `days_ahead` days."""
    daily_dir.mkdir(parents=True, exist_ok=True)
    today = date.today()
    created = 0

    for offset in range(days_ahead):
        target_day = today + timedelta(days=offset)
        date_key = target_day.isoformat()  # YYYY-MM-DD
        file_path = daily_dir / f"{date_key}.json"
        if file_path.exists():
            continue

        tier_key, diff_label = GULF_WEEK_LABELS[target_day.weekday()]
        puzzle_id = f"{id_prefix}_daily_{date_key}"

        while True:
            candidate = tier_factories[tier_key](puzzle_id)
            candidate["difficultyLabel"] = diff_label
            fp = puzzle_fingerprint(candidate)
            if fp not in seen_hashes:
                seen_hashes.add(fp)
                file_path.write_text(
                    json.dumps(candidate, indent=2), encoding="utf-8"
                )
                created += 1
                print(
                    f"Published Daily {file_path} ({diff_label})",
                    flush=True,
                )
                break

    return created

def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    total_created = 0

    # 1. Kakuro
    kakuro_dir = repo_root / "kakuro"
    kakuro_seen = load_existing_fingerprints([kakuro_dir])
    total_created += generate_batch_for_tier(
        kakuro_dir, "easy", "easy", "Easy", "6×6", kakuro_seen,
        lambda pid: generate_kakuro_puzzle(pid, "easy", rows=6, cols=6),
    )
    total_created += generate_batch_for_tier(
        kakuro_dir, "medium", "medium", "Medium", "8×8", kakuro_seen,
        lambda pid: generate_kakuro_puzzle(pid, "medium", rows=8, cols=8),
    )
    total_created += generate_batch_for_tier(
        kakuro_dir, "hard", "hard", "Hard", "10×10", kakuro_seen,
        lambda pid: generate_kakuro_puzzle(pid, "hard", rows=10, cols=10),
    )
    total_created += generate_daily_batch(
        kakuro_dir / "daily", "kakuro", kakuro_seen,
        {
            "daily_easy":   lambda pid: generate_kakuro_puzzle(pid, "daily", rows=6, cols=6),
            "daily_med":    lambda pid: generate_kakuro_puzzle(pid, "daily", rows=8, cols=8),
            "daily_hard":   lambda pid: generate_kakuro_puzzle(pid, "daily", rows=10, cols=10),
            "daily_expert": lambda pid: generate_kakuro_puzzle(pid, "daily", rows=10, cols=10),
        },
    )

    # 2. Takuzu
    takuzu_dir = repo_root / "takuzu"
    takuzu_seen = load_existing_fingerprints([takuzu_dir])
    total_created += generate_batch_for_tier(
        takuzu_dir, "takuzu_easy", "easy", "Easy", "6×6", takuzu_seen,
        lambda pid: generate_takuzu_puzzle(pid, "easy", size=6, min_clues_ratio=0.38),
    )
    total_created += generate_batch_for_tier(
        takuzu_dir, "takuzu_medium", "medium", "Medium", "8×8", takuzu_seen,
        lambda pid: generate_takuzu_puzzle(pid, "medium", size=8, min_clues_ratio=0.34),
    )
    total_created += generate_batch_for_tier(
        takuzu_dir, "takuzu_hard", "hard", "Hard", "10×10", takuzu_seen,
        lambda pid: generate_takuzu_puzzle(pid, "hard", size=10, min_clues_ratio=0.30),
    )
    total_created += generate_daily_batch(
        takuzu_dir / "daily", "takuzu", takuzu_seen,
        {
            "daily_easy":   lambda pid: generate_takuzu_puzzle(pid, "daily", size=6, min_clues_ratio=0.38),
            "daily_med":    lambda pid: generate_takuzu_puzzle(pid, "daily", size=8, min_clues_ratio=0.34),
            "daily_hard":   lambda pid: generate_takuzu_puzzle(pid, "daily", size=10, min_clues_ratio=0.32),
            "daily_expert": lambda pid: generate_takuzu_puzzle(pid, "daily", size=10, min_clues_ratio=0.28),
        },
    )

    # 3. Hashi
    hashi_dir = repo_root / "hashi"
    hashi_seen = load_existing_fingerprints([hashi_dir])
    total_created += generate_batch_for_tier(
        hashi_dir, "hashi_easy", "easy", "Easy", "7×7", hashi_seen,
        lambda pid: generate_hashi_puzzle(pid, "easy", size=7, target_islands=10, max_nodes=12000),
    )
    total_created += generate_batch_for_tier(
        hashi_dir, "hashi_medium", "medium", "Medium", "9×9", hashi_seen,
        lambda pid: generate_hashi_puzzle(pid, "medium", size=9, target_islands=16, max_nodes=25000),
    )
    total_created += generate_batch_for_tier(
        hashi_dir, "hashi_hard", "hard", "Hard", "11×11", hashi_seen,
        lambda pid: generate_hashi_puzzle(pid, "hard", size=11, target_islands=22, max_nodes=45000),
    )
    total_created += generate_daily_batch(
        hashi_dir / "daily", "hashi", hashi_seen,
        {
            "daily_easy":   lambda pid: generate_hashi_puzzle(pid, "daily", size=7, target_islands=10, max_nodes=12000),
            "daily_med":    lambda pid: generate_hashi_puzzle(pid, "daily", size=9, target_islands=16, max_nodes=25000),
            "daily_hard":   lambda pid: generate_hashi_puzzle(pid, "daily", size=11, target_islands=22, max_nodes=45000),
            "daily_expert": lambda pid: generate_hashi_puzzle(pid, "daily", size=11, target_islands=24, max_nodes=55000),
        },
    )

    # 4. Sum 1000
    sum_dir = repo_root / "sum1000"
    sum_seen = load_existing_fingerprints([sum_dir])
    total_created += generate_batch_for_tier(
        sum_dir, "sum1000_easy", "easy", "Easy", "3×500", sum_seen,
        lambda pid: generate_sum1000_puzzle(pid, "easy", num_rows=3, target=500, base_range=(10, 95)),
    )
    total_created += generate_batch_for_tier(
        sum_dir, "sum1000_medium", "medium", "Medium", "3×1000", sum_seen,
        lambda pid: generate_sum1000_puzzle(pid, "medium", num_rows=3, target=1000, base_range=(12, 180)),
    )
    total_created += generate_batch_for_tier(
        sum_dir, "sum1000_hard", "hard", "Hard", "4×1000", sum_seen,
        lambda pid: generate_sum1000_puzzle(pid, "hard", num_rows=4, target=1000, base_range=(15, 220)),
    )
    total_created += generate_daily_batch(
        sum_dir / "daily", "sum1000", sum_seen,
        {
            "daily_easy":   lambda pid: generate_sum1000_puzzle(pid, "daily", num_rows=3, target=500, base_range=(10, 95)),
            "daily_med":    lambda pid: generate_sum1000_puzzle(pid, "daily", num_rows=3, target=1000, base_range=(12, 180)),
            "daily_hard":   lambda pid: generate_sum1000_puzzle(pid, "daily", num_rows=4, target=1000, base_range=(15, 220)),
            "daily_expert": lambda pid: generate_sum1000_puzzle(pid, "daily", num_rows=4, target=2000, base_range=(45, 420)),
        },
    )

    # 5. Arrange the Numbers
    arrange_dir = repo_root / "arrange"
    arrange_seen = load_existing_fingerprints([arrange_dir])
    total_created += generate_batch_for_tier(
        arrange_dir, "arrange_easy", "easy", "Easy", "3×4 Nums", arrange_seen,
        lambda pid: generate_arrange_puzzle(pid, "easy", num_rows=3, num_count=4, op_pool=["+", "-", "×"], num_range=(2, 16), max_solutions=2),
    )
    total_created += generate_batch_for_tier(
        arrange_dir, "arrange_medium", "medium", "Medium", "3×5 Nums", arrange_seen,
        lambda pid: generate_arrange_puzzle(pid, "medium", num_rows=3, num_count=5, op_pool=["+", "-", "×", "÷"], num_range=(2, 25), max_solutions=1),
    )
    total_created += generate_batch_for_tier(
        arrange_dir, "arrange_hard", "hard", "Hard", "4×5 Nums", arrange_seen,
        lambda pid: generate_arrange_puzzle(pid, "hard", num_rows=4, num_count=5, op_pool=["+", "-", "×", "÷"], num_range=(2, 32), max_solutions=1),
    )
    total_created += generate_daily_batch(
        arrange_dir / "daily", "arrange", arrange_seen,
        {
            "daily_easy":   lambda pid: generate_arrange_puzzle(pid, "daily", num_rows=3, num_count=4, op_pool=["+", "-", "×"], num_range=(2, 16), max_solutions=2),
            "daily_med":    lambda pid: generate_arrange_puzzle(pid, "daily", num_rows=3, num_count=5, op_pool=["+", "-", "×", "÷"], num_range=(2, 25), max_solutions=1),
            "daily_hard":   lambda pid: generate_arrange_puzzle(pid, "daily", num_rows=4, num_count=5, op_pool=["+", "-", "×", "÷"], num_range=(2, 32), max_solutions=1),
            "daily_expert": lambda pid: generate_arrange_puzzle(pid, "daily", num_rows=4, num_count=5, op_pool=["+", "-", "×", "÷"], num_range=(2, 40), max_solutions=1),
        },
    )

    # 6. Number Cross
    nc_dir = repo_root / "number_cross"
    nc_seen = load_existing_fingerprints([nc_dir])
    total_created += generate_batch_for_tier(
        nc_dir, "numcross_easy", "easy", "Easy", "3×3 Grid", nc_seen,
        lambda pid: generate_number_cross_puzzle(pid, "easy", size=3, num_range=(1, 13), given_count=0),
    )
    total_created += generate_batch_for_tier(
        nc_dir, "numcross_medium", "medium", "Medium", "3×3 Pro", nc_seen,
        lambda pid: generate_number_cross_puzzle(pid, "medium", size=3, num_range=(6, 26), given_count=0),
    )
    total_created += generate_batch_for_tier(
        nc_dir, "numcross_hard", "hard", "Hard", "4×4 Grid", nc_seen,
        lambda pid: generate_number_cross_puzzle(pid, "hard", size=4, num_range=(2, 24), given_count=4),
    )
    total_created += generate_daily_batch(
        nc_dir / "daily", "numcross", nc_seen,
        {
            "daily_easy":   lambda pid: generate_number_cross_puzzle(pid, "daily", size=3, num_range=(1, 13), given_count=0),
            "daily_med":    lambda pid: generate_number_cross_puzzle(pid, "daily", size=3, num_range=(6, 26), given_count=0),
            "daily_hard":   lambda pid: generate_number_cross_puzzle(pid, "daily", size=4, num_range=(2, 24), given_count=4),
            "daily_expert": lambda pid: generate_number_cross_puzzle(pid, "daily", size=4, num_range=(4, 30), given_count=2),
        },
    )

    # 7. Linked Sums
    ls_dir = repo_root / "linked_sums"
    ls_seen = load_existing_fingerprints([ls_dir])
    total_created += generate_batch_for_tier(
        ls_dir, "linked_easy", "easy", "Easy", "6 Slots", ls_seen,
        lambda pid: generate_linked_sums_puzzle(pid, "easy", empty_count=6, num_range=(2, 35), seen_hashes=set()),
    )
    total_created += generate_batch_for_tier(
        ls_dir, "linked_medium", "medium", "Medium", "9 Slots", ls_seen,
        lambda pid: generate_linked_sums_puzzle(pid, "medium", empty_count=9, num_range=(2, 60), seen_hashes=set()),
    )
    total_created += generate_batch_for_tier(
        ls_dir, "linked_hard", "hard", "Hard", "11 Slots", ls_seen,
        lambda pid: generate_linked_sums_puzzle(pid, "hard", empty_count=11, num_range=(3, 75), seen_hashes=set()),
    )
    total_created += generate_daily_batch(
        ls_dir / "daily", "linked", ls_seen,
        {
            "daily_easy":   lambda pid: generate_linked_sums_puzzle(pid, "daily", empty_count=6, num_range=(2, 35), seen_hashes=set()),
            "daily_med":    lambda pid: generate_linked_sums_puzzle(pid, "daily", empty_count=9, num_range=(2, 60), seen_hashes=set()),
            "daily_hard":   lambda pid: generate_linked_sums_puzzle(pid, "daily", empty_count=11, num_range=(3, 75), seen_hashes=set()),
            "daily_expert": lambda pid: generate_linked_sums_puzzle(pid, "daily", empty_count=11, num_range=(5, 95), seen_hashes=set()),
        },
    )

    print(f"\nBatch complete: {total_created} unique puzzles generated!", flush=True)

if __name__ == "__main__":
    main()