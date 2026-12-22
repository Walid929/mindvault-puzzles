import json
import random
from pathlib import Path
from puzzle_dedup import generate_unique, load_existing_fingerprints

PACK_COUNT = 30
DAILY_POOL_SIZE = 20


def has_unique_partition(bases: list[int], tiles: list[int], target: int) -> bool:
    """
    Verifies that the 2*R tiles can be partitioned into R unordered pairs
    that match (target - bases[row]) in only ONE unique way.
    """
    num_rows = len(bases)
    needed = [target - b for b in bases]
    n = len(tiles)
    used = [False] * n
    solutions: set[tuple[tuple[int, int], ...]] = set()

    def solve_by_row(row_idx: int, assigned: list[tuple[int, int]]) -> None:
        if len(solutions) >= 2:
            return
        if row_idx == num_rows:
            solutions.add(tuple(assigned))
            return

        req = needed[row_idx]
        tried_pairs: set[tuple[int, int]] = set()
        for i in range(n):
            if used[i]:
                continue
            for j in range(i + 1, n):
                if used[j]:
                    continue
                if tiles[i] + tiles[j] == req:
                    pair = (min(tiles[i], tiles[j]), max(tiles[i], tiles[j]))
                    if pair in tried_pairs:
                        continue
                    tried_pairs.add(pair)
                    used[i] = True
                    used[j] = True
                    assigned.append(pair)
                    solve_by_row(row_idx + 1, assigned)
                    assigned.pop()
                    used[i] = False
                    used[j] = False
                    if len(solutions) >= 2:
                        return

    solve_by_row(0, [])
    return len(solutions) == 1


def generate_sum1000_puzzle(
    puzzle_id: str,
    difficulty: str,
    num_rows: int,
    target: int,
    base_range: tuple[int, int],
) -> dict:
    """Generates a uniquely solvable Sum 1000 puzzle formatted for Flutter."""
    while True:
        bases = random.sample(range(base_range[0], base_range[1] + 1), num_rows)
        equations = []
        all_tiles: list[int] = []
        valid = True

        for b in bases:
            rem = target - b
            min_tile = max(15, int(rem * 0.18))
            max_tile = int(rem * 0.48)
            if min_tile >= max_tile:
                valid = False
                break
            t1 = random.randint(min_tile, max_tile)
            t2 = rem - t1
            if t1 == t2 or t1 in all_tiles or t2 in all_tiles:
                valid = False
                break
            all_tiles.extend([t1, t2])
            equations.append({
                "base": b,
                "target": target,
                "solution": [t1, t2],
            })

        if not valid or len(set(all_tiles)) != num_rows * 2:
            continue

        bank = all_tiles[:]
        random.shuffle(bank)

        if has_unique_partition(bases, bank, target):
            return {
                "id": puzzle_id,
                "difficulty": difficulty,
                "target": target,
                "bank": bank,
                "equations": equations,
            }


def print_sum1000(data: dict, output_path: Path) -> None:
    """Echoes the generated Sum 1000 puzzle in the terminal."""
    print(f"\n{'=' * 44}", flush=True)
    print(
        f"Generated: {data['id']} "
        f"[{data['difficulty'].upper()} | {len(data['equations'])} rows | Target {data['target']}]",
        flush=True,
    )
    print(f"Saved to:  {output_path}", flush=True)
    print(f"Bank:      {data['bank']}", flush=True)
    print(f"{'-' * 44}", flush=True)
    for eq in data["equations"]:
        print(
            f"  {eq['base']:>4} + [ ___ ] + [ ___ ] = {eq['target']}   "
            f"(sol: {eq['solution'][0]} + {eq['solution'][1]})",
            flush=True,
        )
    print(f"{'=' * 44}", flush=True)


if __name__ == "__main__":
    print(
        f"Starting Sum 1000 puzzle generator ({PACK_COUNT}/pack, {DAILY_POOL_SIZE}/daily tier)...",
        flush=True,
    )

    root_dir = Path(__file__).resolve().parent.parent
    out_dir = root_dir / "assets" / "sum1000"
    daily_dir = out_dir / "daily"
    out_dir.mkdir(parents=True, exist_ok=True)
    daily_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes = load_existing_fingerprints([out_dir])
    print(f"Loaded {len(seen_hashes)} existing puzzle fingerprints.", flush=True)

    # 1. Easy pack: 3 rows summing to 500 (6 tiles)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"easy_{i:02d}.json"
        if file_path.exists():
            continue
        easy = generate_unique(
            seen_hashes,
            generate_sum1000_puzzle,
            f"sum1000_easy_{i:02d}",
            "easy",
            num_rows=3,
            target=500,
            base_range=(10, 95),
        )
        file_path.write_text(json.dumps(easy, indent=2), encoding="utf-8")
        print_sum1000(easy, file_path)

    # 2. Medium pack: 3 rows summing to 1000 (6 tiles — classic newspaper format)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"medium_{i:02d}.json"
        if file_path.exists():
            continue
        med = generate_unique(
            seen_hashes,
            generate_sum1000_puzzle,
            f"sum1000_medium_{i:02d}",
            "medium",
            num_rows=3,
            target=1000,
            base_range=(12, 180),
        )
        file_path.write_text(json.dumps(med, indent=2), encoding="utf-8")
        print_sum1000(med, file_path)

    # 3. Hard pack: 4 rows summing to 1000 (8 tiles)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"hard_{i:02d}.json"
        if file_path.exists():
            continue
        hard = generate_unique(
            seen_hashes,
            generate_sum1000_puzzle,
            f"sum1000_hard_{i:02d}",
            "hard",
            num_rows=4,
            target=1000,
            base_range=(15, 220),
        )
        file_path.write_text(json.dumps(hard, indent=2), encoding="utf-8")
        print_sum1000(hard, file_path)

    # 4. Tiered Daily Challenge Pools (20 per weekday tier)
    # Gulf-week scaling: Sun & Mon = Easy | Tue & Wed = Med | Thu & Sat = Hard | Fri = Expert
    daily_tiers = [
        ("daily_easy",   3, 500,  (10, 95)),   # Sun & Mon
        ("daily_med",    3, 1000, (12, 180)),  # Tue & Wed
        ("daily_hard",   4, 1000, (15, 220)),  # Thu & Sat
        ("daily_expert", 4, 2000, (45, 420)),  # Fri
    ]

    for prefix, r_count, tgt, b_range in daily_tiers:
        for i in range(1, DAILY_POOL_SIZE + 1):
            file_path = daily_dir / f"{prefix}_{i:02d}.json"
            if file_path.exists():
                continue
            daily = generate_unique(
                seen_hashes,
                generate_sum1000_puzzle,
                f"sum1000_{prefix}_{i:02d}",
                "daily",
                num_rows=r_count,
                target=tgt,
                base_range=b_range,
            )
            file_path.write_text(json.dumps(daily, indent=2), encoding="utf-8")
            print_sum1000(daily, file_path)

    total_files = PACK_COUNT * 3 + DAILY_POOL_SIZE * 4
    print(
        f"\nAll {total_files} Sum 1000 puzzles generated and saved successfully!",
        flush=True,
    )