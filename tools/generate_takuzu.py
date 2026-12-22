import json
import random
from pathlib import Path
from puzzle_dedup import generate_unique, load_existing_fingerprints

PACK_COUNT = 30
DAILY_POOL_SIZE = 20


def generate_solution(n: int) -> list[list[int]]:
    """Generates a complete, valid N x N Takuzu solved board."""
    half = n // 2
    grid = [[-1] * n for _ in range(n)]
    col_zeros = [0] * n
    col_ones = [0] * n
    completed_rows: set[tuple[int, ...]] = set()

    def backtrack(r: int, c: int, row_zeros: int, row_ones: int) -> bool:
        if r == n:
            cols = {
                tuple(grid[row_i][col_i] for row_i in range(n))
                for col_i in range(n)
            }
            return len(cols) == n

        next_r, next_c = (r, c + 1) if c + 1 < n else (r + 1, 0)

        candidates = [0, 1]
        random.shuffle(candidates)

        for val in candidates:
            if val == 0 and (row_zeros + 1 > half or col_zeros[c] + 1 > half):
                continue
            if val == 1 and (row_ones + 1 > half or col_ones[c] + 1 > half):
                continue

            if c >= 2 and grid[r][c - 1] == val and grid[r][c - 2] == val:
                continue
            if r >= 2 and grid[r - 1][c] == val and grid[r - 2][c] == val:
                continue

            grid[r][c] = val
            if val == 0:
                col_zeros[c] += 1
            else:
                col_ones[c] += 1

            row_ok = True
            row_tuple = ()
            if next_c == 0:
                row_tuple = tuple(grid[r])
                if row_tuple in completed_rows:
                    row_ok = False
                else:
                    completed_rows.add(row_tuple)

            if row_ok:
                next_rz = 0 if next_c == 0 else row_zeros + (1 if val == 0 else 0)
                next_ro = 0 if next_c == 0 else row_ones + (1 if val == 1 else 0)
                if backtrack(next_r, next_c, next_rz, next_ro):
                    return True

            if next_c == 0 and row_ok:
                completed_rows.remove(row_tuple)

            grid[r][c] = -1
            if val == 0:
                col_zeros[c] -= 1
            else:
                col_ones[c] -= 1

        return False

    while True:
        grid = [[-1] * n for _ in range(n)]
        col_zeros = [0] * n
        col_ones = [0] * n
        completed_rows.clear()
        if backtrack(0, 0, 0, 0):
            return grid


def has_unique_solution(puzzle: list[list[int | None]]) -> bool:
    """Fast constraint-propagation + MRV solver verifying exactly 1 solution."""
    n = len(puzzle)
    half = n // 2
    board = [row[:] for row in puzzle]
    solutions = 0

    def get_valid_values(r: int, c: int) -> list[int]:
        valid = []
        for val in (0, 1):
            if c >= 2 and board[r][c - 1] == val and board[r][c - 2] == val:
                continue
            if c + 2 < n and board[r][c + 1] == val and board[r][c + 2] == val:
                continue
            if 1 <= c <= n - 2 and board[r][c - 1] == val and board[r][c + 1] == val:
                continue

            if r >= 2 and board[r - 1][c] == val and board[r - 2][c] == val:
                continue
            if r + 2 < n and board[r + 1][c] == val and board[r + 2][c] == val:
                continue
            if 1 <= r <= n - 2 and board[r - 1][c] == val and board[r + 1][c] == val:
                continue

            if sum(1 for x in board[r] if x == val) + 1 > half:
                continue
            if sum(1 for row_i in range(n) if board[row_i][c] == val) + 1 > half:
                continue

            valid.append(val)
        return valid

    def lines_are_unique() -> bool:
        complete_rows = [tuple(row) for row in board if None not in row]
        if len(complete_rows) != len(set(complete_rows)):
            return False
        complete_cols = []
        for c in range(n):
            col = tuple(board[r][c] for r in range(n))
            if None not in col:
                complete_cols.append(col)
        return len(complete_cols) == len(set(complete_cols))

    def solve():
        nonlocal solutions
        if solutions >= 2:
            return

        forced: list[tuple[int, int]] = []
        while True:
            progressed = False
            for r in range(n):
                for c in range(n):
                    if board[r][c] is None:
                        cands = get_valid_values(r, c)
                        if not cands:
                            for fr, fc in forced:
                                board[fr][fc] = None
                            return
                        if len(cands) == 1:
                            board[r][c] = cands[0]
                            forced.append((r, c))
                            progressed = True
            if not progressed:
                break

        if not lines_are_unique():
            for fr, fc in forced:
                board[fr][fc] = None
            return

        next_cell = None
        for r in range(n):
            for c in range(n):
                if board[r][c] is None:
                    next_cell = (r, c)
                    break
            if next_cell is not None:
                break

        if next_cell is None:
            solutions += 1
        else:
            r, c = next_cell
            for val in get_valid_values(r, c):
                board[r][c] = val
                solve()
                board[r][c] = None
                if solutions >= 2:
                    break

        for fr, fc in forced:
            board[fr][fc] = None

    solve()
    return solutions == 1


def generate_takuzu_puzzle(
    puzzle_id: str,
    difficulty: str,
    size: int,
    min_clues_ratio: float = 0.34,
) -> dict:
    """Generates a uniquely solvable Takuzu puzzle formatted for Flutter."""
    solution = generate_solution(size)
    puzzle: list[list[int | None]] = [row[:] for row in solution]

    coords = [(r, c) for r in range(size) for c in range(size)]
    random.shuffle(coords)

    min_clues = int(size * size * min_clues_ratio)
    current_clues = size * size

    for r, c in coords:
        if current_clues <= min_clues:
            break
        backup = puzzle[r][c]
        puzzle[r][c] = None
        if has_unique_solution(puzzle):
            current_clues -= 1
        else:
            puzzle[r][c] = backup

    return {
        "id": puzzle_id,
        "difficulty": difficulty,
        "size": size,
        "solution": solution,
        "puzzle": puzzle,
    }


def print_takuzu(data: dict, output_path: Path) -> None:
    """Echoes the generated Takuzu puzzle grid clearly in the terminal."""
    print(f"\n{'=' * 40}", flush=True)
    print(
        f"Generated: {data['id']} "
        f"[{data['difficulty'].upper()} | {data['size']}x{data['size']}]",
        flush=True,
    )
    print(f"Saved to:  {output_path}", flush=True)
    print(f"{'-' * 40}", flush=True)
    for row in data["puzzle"]:
        line = " ".join("·" if v is None else str(v) for v in row)
        print(f"  {line}", flush=True)
    print(f"{'=' * 40}", flush=True)


if __name__ == "__main__":
    print(
        f"Starting Takuzu puzzle generator ({PACK_COUNT}/pack, {DAILY_POOL_SIZE}/daily tier)...",
        flush=True,
    )

    root_dir = Path(__file__).resolve().parent.parent
    out_dir = root_dir / "assets" / "takuzu"
    daily_dir = out_dir / "daily"
    out_dir.mkdir(parents=True, exist_ok=True)
    daily_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes = load_existing_fingerprints([out_dir])
    print(f"Loaded {len(seen_hashes)} existing puzzle fingerprints.", flush=True)

    # 1. Easy (6x6) pack
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"easy_{i:02d}.json"
        if file_path.exists():
            continue
        easy = generate_unique(
            seen_hashes,
            generate_takuzu_puzzle,
            f"takuzu_easy_{i:02d}",
            "easy",
            size=6,
            min_clues_ratio=0.38,
        )
        file_path.write_text(json.dumps(easy, indent=2), encoding="utf-8")
        print_takuzu(easy, file_path)

    # 2. Medium (8x8) pack
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"medium_{i:02d}.json"
        if file_path.exists():
            continue
        med = generate_unique(
            seen_hashes,
            generate_takuzu_puzzle,
            f"takuzu_medium_{i:02d}",
            "medium",
            size=8,
            min_clues_ratio=0.34,
        )
        file_path.write_text(json.dumps(med, indent=2), encoding="utf-8")
        print_takuzu(med, file_path)

    # 3. Hard (10x10) pack
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"hard_{i:02d}.json"
        if file_path.exists():
            continue
        hard = generate_unique(
            seen_hashes,
            generate_takuzu_puzzle,
            f"takuzu_hard_{i:02d}",
            "hard",
            size=10,
            min_clues_ratio=0.30,
        )
        file_path.write_text(json.dumps(hard, indent=2), encoding="utf-8")
        print_takuzu(hard, file_path)

    # 4. Tiered Daily Challenge Pools
    # Gulf-week scaling: Sun & Mon = Easy | Tue & Wed = Med | Thu & Sat = Hard | Fri = Expert
    daily_tiers = [
        ("daily_easy",   6,  0.38),  # Sun & Mon
        ("daily_med",    8,  0.34),  # Tue & Wed
        ("daily_hard",   10, 0.32),  # Thu & Sat
        ("daily_expert", 10, 0.28),  # Fri
    ]

    for prefix, sz, ratio in daily_tiers:
        for i in range(1, DAILY_POOL_SIZE + 1):
            file_path = daily_dir / f"{prefix}_{i:02d}.json"
            if file_path.exists():
                continue
            daily = generate_unique(
                seen_hashes,
                generate_takuzu_puzzle,
                f"takuzu_{prefix}_{i:02d}",
                "daily",
                size=sz,
                min_clues_ratio=ratio,
            )
            file_path.write_text(json.dumps(daily, indent=2), encoding="utf-8")
            print_takuzu(daily, file_path)

    total_files = PACK_COUNT * 3 + DAILY_POOL_SIZE * 4
    print(
        f"\nAll {total_files} Takuzu puzzles generated and saved successfully!",
        flush=True,
    )