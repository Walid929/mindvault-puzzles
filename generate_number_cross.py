import json
import random
from pathlib import Path
from puzzle_dedup import generate_unique, load_existing_fingerprints

PACK_COUNT = 30
DAILY_POOL_SIZE = 20


def has_unique_grid_solution(
    size: int,
    givens: list[list[int | None]],
    bank: list[int],
    row_targets: list[int],
    col_targets: list[int],
) -> bool:
    """Backtracking solver with row/col bound pruning verifying exactly 1 solution."""
    empty_coords = [
        (r, c)
        for r in range(size)
        for c in range(size)
        if givens[r][c] is None
    ]
    n_empty = len(empty_coords)
    used = [False] * len(bank)

    row_sums = [
        sum(givens[r][c] or 0 for c in range(size))
        for r in range(size)
    ]
    col_sums = [
        sum(givens[r][c] or 0 for r in range(size))
        for c in range(size)
    ]
    row_rem = [
        sum(1 for c in range(size) if givens[r][c] is None)
        for r in range(size)
    ]
    col_rem = [
        sum(1 for r in range(size) if givens[r][c] is None)
        for c in range(size)
    ]

    solutions = 0

    def solve(idx: int) -> None:
        nonlocal solutions
        if solutions >= 2:
            return
        if idx == n_empty:
            solutions += 1
            return

        r, c = empty_coords[idx]
        avail = [bank[i] for i in range(len(bank)) if not used[i]]
        min_v = avail[0]
        max_v = avail[-1]

        for i in range(len(bank)):
            if used[i]:
                continue
            val = bank[i]

            new_r_sum = row_sums[r] + val
            new_c_sum = col_sums[c] + val
            rem_r = row_rem[r] - 1
            rem_c = col_rem[c] - 1

            if rem_r == 0 and new_r_sum != row_targets[r]:
                continue
            if rem_c == 0 and new_c_sum != col_targets[c]:
                continue
            if rem_r > 0 and (
                new_r_sum + rem_r * min_v > row_targets[r]
                or new_r_sum + rem_r * max_v < row_targets[r]
            ):
                continue
            if rem_c > 0 and (
                new_c_sum + rem_c * min_v > col_targets[c]
                or new_c_sum + rem_c * max_v < col_targets[c]
            ):
                continue

            used[i] = True
            row_sums[r] = new_r_sum
            col_sums[c] = new_c_sum
            row_rem[r] = rem_r
            col_rem[c] = rem_c

            solve(idx + 1)

            used[i] = False
            row_sums[r] -= val
            col_sums[c] -= val
            row_rem[r] += 1
            col_rem[c] += 1

            if solutions >= 2:
                return

    solve(0)
    return solutions == 1


def generate_number_cross_puzzle(
    puzzle_id: str,
    difficulty: str,
    size: int,
    num_range: tuple[int, int],
    given_count: int = 0,
) -> dict:
    """Generates a uniquely solvable Number Cross puzzle formatted for Flutter."""
    total_cells = size * size
    all_coords = [(r, c) for r in range(size) for c in range(size)]

    while True:
        nums = random.sample(range(num_range[0], num_range[1] + 1), total_cells)
        solution = [
            [nums[r * size + c] for c in range(size)]
            for r in range(size)
        ]
        row_targets = [sum(solution[r]) for r in range(size)]
        col_targets = [
            sum(solution[r][c] for r in range(size))
            for c in range(size)
        ]

        given_set = set(random.sample(all_coords, given_count))
        givens: list[list[int | None]] = [
            [
                solution[r][c] if (r, c) in given_set else None
                for c in range(size)
            ]
            for r in range(size)
        ]

        bank_sorted = sorted(
            solution[r][c]
            for r in range(size)
            for c in range(size)
            if (r, c) not in given_set
        )

        if has_unique_grid_solution(size, givens, bank_sorted, row_targets, col_targets):
            bank_shuffled = bank_sorted[:]
            random.shuffle(bank_shuffled)
            return {
                "id": puzzle_id,
                "difficulty": difficulty,
                "size": size,
                "rowTargets": row_targets,
                "colTargets": col_targets,
                "givens": givens,
                "solution": solution,
                "bank": bank_shuffled,
            }


def print_number_cross(data: dict, output_path: Path) -> None:
    size = data["size"]
    print(f"\n{'=' * 44}", flush=True)
    print(
        f"Generated: {data['id']} "
        f"[{data['difficulty'].upper()} | {size}x{size} | {len(data['bank'])} tiles]",
        flush=True,
    )
    print(f"Saved to:  {output_path}", flush=True)
    print(f"Bank:      {data['bank']}", flush=True)
    print(f"{'-' * 44}", flush=True)
    for r in range(size):
        cells = "  ".join(
            f"{v:>2}" if v is not None else "__" for v in data["givens"][r]
        )
        print(f"  {cells}   = {data['rowTargets'][r]}", flush=True)
    cols_line = "  ".join(f"{t:>2}" for t in data["colTargets"])
    print(f"  {cols_line}", flush=True)
    print(f"{'=' * 44}", flush=True)


if __name__ == "__main__":
    print(
        f"Starting Number Cross generator ({PACK_COUNT}/pack, {DAILY_POOL_SIZE}/daily tier)...",
        flush=True,
    )

    root_dir = Path(__file__).resolve().parent.parent
    out_dir = root_dir / "assets" / "number_cross"
    daily_dir = out_dir / "daily"
    out_dir.mkdir(parents=True, exist_ok=True)
    daily_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes = load_existing_fingerprints([out_dir])
    print(f"Loaded {len(seen_hashes)} existing puzzle fingerprints.", flush=True)

    # 1. Easy pack: 3x3 (9 tiles, 0 givens — classic newspaper format)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"easy_{i:02d}.json"
        if file_path.exists():
            continue
        easy = generate_unique(
            seen_hashes,
            generate_number_cross_puzzle,
            f"numcross_easy_{i:02d}",
            "easy",
            size=3,
            num_range=(1, 13),
            given_count=0,
        )
        file_path.write_text(json.dumps(easy, indent=2), encoding="utf-8")
        print_number_cross(easy, file_path)

    # 2. Medium pack: 3x3 (9 tiles, larger 2-digit numbers)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"medium_{i:02d}.json"
        if file_path.exists():
            continue
        med = generate_unique(
            seen_hashes,
            generate_number_cross_puzzle,
            f"numcross_medium_{i:02d}",
            "medium",
            size=3,
            num_range=(6, 26),
            given_count=0,
        )
        file_path.write_text(json.dumps(med, indent=2), encoding="utf-8")
        print_number_cross(med, file_path)

    # 3. Hard pack: 4x4 (12 bank tiles, 4 given anchors)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"hard_{i:02d}.json"
        if file_path.exists():
            continue
        hard = generate_unique(
            seen_hashes,
            generate_number_cross_puzzle,
            f"numcross_hard_{i:02d}",
            "hard",
            size=4,
            num_range=(2, 24),
            given_count=4,
        )
        file_path.write_text(json.dumps(hard, indent=2), encoding="utf-8")
        print_number_cross(hard, file_path)

    # 4. Gulf-week Daily Challenge Pools
    daily_tiers = [
        ("daily_easy",   3, (1, 13), 0),  # Sun & Mon
        ("daily_med",    3, (6, 26), 0),  # Tue & Wed
        ("daily_hard",   4, (2, 24), 4),  # Thu & Sat
        ("daily_expert", 4, (4, 30), 2),  # Fri
    ]

    for prefix, sz, n_range, g_cnt in daily_tiers:
        for i in range(1, DAILY_POOL_SIZE + 1):
            file_path = daily_dir / f"{prefix}_{i:02d}.json"
            if file_path.exists():
                continue
            daily = generate_unique(
                seen_hashes,
                generate_number_cross_puzzle,
                f"numcross_{prefix}_{i:02d}",
                "daily",
                size=sz,
                num_range=n_range,
                given_count=g_cnt,
            )
            file_path.write_text(json.dumps(daily, indent=2), encoding="utf-8")
            print_number_cross(daily, file_path)

    total_files = PACK_COUNT * 3 + DAILY_POOL_SIZE * 4
    print(f"\nAll {total_files} Number Cross puzzles generated successfully!", flush=True)