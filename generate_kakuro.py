import itertools
import json
import random
from pathlib import Path
from puzzle_dedup import generate_unique, load_existing_fingerprints

PACK_COUNT = 30
DAILY_POOL_SIZE = 20

COMBO_CACHE: dict[tuple[int, int], list[tuple[int, ...]]] = {}
for length in range(1, 10):
    for digits in itertools.combinations(range(1, 10), length):
        s = sum(digits)
        COMBO_CACHE.setdefault((length, s), []).append(digits)

BIASED_DIGITS = [1, 2, 8, 9, 1, 2, 8, 9, 1, 9, 3, 7, 4, 6, 5]

# Small, fast-solving symmetric templates (4x4 room = 5x5 with clue border, 6x6, 8x8)
SMALL_TEMPLATES = {
    5: [
        [
            "..#.",
            "....",
            ".#..",
            "....",
        ],
        [
            "...#",
            "....",
            "....",
            "#...",
        ],
    ],
    6: [
        [
            "..#..",
            "...#.",
            "#...#",
            ".#...",
            "..#..",
        ],
        [
            ".#...",
            "...#.",
            "..#..",
            ".#...",
            "...#.",
        ],
    ],
    8: [
        [
            "..#..#.",
            "....#..",
            "#..#...",
            "..#.#..",
            "...#..#",
            "..#....",
            ".#..#..",
        ],
        [
            "...#..#",
            "..#....",
            "....#..",
            "#..#..#",
            "..#....",
            "....#..",
            "#..#...",
        ],
    ],
}


def transform_grid(grid: list[list[bool]]) -> list[list[bool]]:
    g = [row[:] for row in grid]
    if random.choice([True, False]):
        g = [list(reversed(row)) for row in g]
    if random.choice([True, False]):
        g = list(reversed(g))
    if random.choice([True, False]):
        g = [list(col) for col in zip(*g)]
    return g


def build_small_mask(size: int) -> list[list[bool]]:
    raw_lines = random.choice(SMALL_TEMPLATES[size])
    interior = [[ch == "." for ch in line] for line in raw_lines]
    interior = transform_grid(interior)

    mask = [[False] * size for _ in range(size)]
    for r in range(size - 1):
        for c in range(size - 1):
            mask[r + 1][c + 1] = interior[r][c]
    return mask


def extract_runs(mask: list[list[bool]]):
    rows, cols = len(mask), len(mask[0])
    across_runs = []
    down_runs = []

    for r in range(1, rows):
        c = 1
        while c < cols:
            if mask[r][c]:
                start_c = c
                cells = []
                while c < cols and mask[r][c]:
                    cells.append((r, c))
                    c += 1
                across_runs.append(((r, start_c - 1), cells))
            else:
                c += 1

    for c in range(1, cols):
        r = 1
        while r < rows:
            if mask[r][c]:
                start_r = r
                cells = []
                while r < rows and mask[r][c]:
                    cells.append((r, c))
                    r += 1
                down_runs.append(((start_r - 1, c), cells))
            else:
                r += 1

    return across_runs, down_runs


def fill_digits(
    mask: list[list[bool]], across_runs, down_runs
) -> dict[tuple[int, int], int] | None:
    open_cells = [
        (r, c)
        for r in range(len(mask))
        for c in range(len(mask[0]))
        if mask[r][c]
    ]
    cell_to_across = {}
    cell_to_down = {}
    for idx, (_, cells) in enumerate(across_runs):
        for cell in cells:
            cell_to_across[cell] = idx
    for idx, (_, cells) in enumerate(down_runs):
        for cell in cells:
            cell_to_down[cell] = idx

    across_used = [set() for _ in across_runs]
    down_used = [set() for _ in down_runs]
    assignment: dict[tuple[int, int], int] = {}

    def backtrack(idx: int) -> bool:
        if idx == len(open_cells):
            return True
        cell = open_cells[idx]
        a_idx = cell_to_across[cell]
        d_idx = cell_to_down[cell]

        pool = BIASED_DIGITS[:]
        random.shuffle(pool)
        digits = list(dict.fromkeys(pool))

        for d in digits:
            if d in across_used[a_idx] or d in down_used[d_idx]:
                continue
            across_used[a_idx].add(d)
            down_used[d_idx].add(d)
            assignment[cell] = d
            if backtrack(idx + 1):
                return True
            across_used[a_idx].remove(d)
            down_used[d_idx].remove(d)
            del assignment[cell]
        return False

    return assignment if backtrack(0) else None


def is_uniquely_solvable(
    mask,
    across_runs,
    down_runs,
    across_sums,
    down_sums,
    max_nodes: int = 2000,
) -> bool:
    open_cells = [
        (r, c)
        for r in range(len(mask))
        for c in range(len(mask[0]))
        if mask[r][c]
    ]
    cell_idx = {cell: i for i, cell in enumerate(open_cells)}

    runs = []
    for (_, cells), target in zip(across_runs, across_sums):
        runs.append(([cell_idx[c] for c in cells], target))
    for (_, cells), target in zip(down_runs, down_sums):
        runs.append(([cell_idx[c] for c in cells], target))

    domains = [set(range(1, 10)) for _ in open_cells]
    solutions = 0
    nodes = 0
    aborted = False

    def collect_allowed(
        c_list: list[int],
        doms: list[set[int]],
        remaining: set[int],
        pos: int,
        current: list[int],
        allowed: list[set[int]],
    ) -> None:
        if pos == len(c_list):
            for i, val in enumerate(current):
                allowed[i].add(val)
            return
        for val in remaining & doms[c_list[pos]]:
            current.append(val)
            collect_allowed(c_list, doms, remaining - {val}, pos + 1, current, allowed)
            current.pop()

    def propagate(doms: list[set[int]]) -> bool:
        changed = True
        while changed:
            changed = False
            for c_list, target in runs:
                length = len(c_list)
                valid_combos = COMBO_CACHE.get((length, target), [])
                if not valid_combos:
                    return False

                allowed_per_pos = [set() for _ in range(length)]
                for combo in valid_combos:
                    combo_set = set(combo)
                    if any(not (doms[c_list[p]] & combo_set) for p in range(length)):
                        continue
                    collect_allowed(c_list, doms, combo_set, 0, [], allowed_per_pos)

                for pos in range(length):
                    new_dom = doms[c_list[pos]] & allowed_per_pos[pos]
                    if not new_dom:
                        return False
                    if len(new_dom) < len(doms[c_list[pos]]):
                        doms[c_list[pos]] = new_dom
                        changed = True
        return True

    def solve(doms: list[set[int]]):
        nonlocal solutions, nodes, aborted
        if solutions >= 2 or aborted:
            return
        nodes += 1
        if nodes > max_nodes:
            aborted = True
            return

        if not propagate(doms):
            return

        unassigned = [i for i, d in enumerate(doms) if len(d) > 1]
        if not unassigned:
            solutions += 1
            return

        pick = min(unassigned, key=lambda i: len(doms[i]))
        for val in sorted(doms[pick]):
            next_doms = [set(d) for d in doms]
            next_doms[pick] = {val}
            solve(next_doms)
            if solutions >= 2 or aborted:
                return

    solve(domains)
    return not aborted and solutions == 1


def build_unique_board(
    size: int,
) -> tuple[list[list[bool]], dict[tuple[int, int], int]]:
    """Generates a single uniquely solvable (size x size) Kakuro board."""
    while True:
        mask = build_small_mask(size)
        across_runs, down_runs = extract_runs(mask)

        for _ in range(50):
            digits = fill_digits(mask, across_runs, down_runs)
            if digits is None:
                continue
            across_sums = [sum(digits[c] for c in cells) for _, cells in across_runs]
            down_sums = [sum(digits[c] for c in cells) for _, cells in down_runs]
            if is_uniquely_solvable(
                mask, across_runs, down_runs, across_sums, down_sums
            ):
                return mask, digits


def format_kakuro_json(
    puzzle_id: str,
    difficulty: str,
    mask: list[list[bool]],
    digits: dict[tuple[int, int], int],
) -> dict:
    rows, cols = len(mask), len(mask[0])
    across_runs, down_runs = extract_runs(mask)
    across_map = {
        clue_pos: sum(digits[c] for c in cells) for clue_pos, cells in across_runs
    }
    down_map = {
        clue_pos: sum(digits[c] for c in cells) for clue_pos, cells in down_runs
    }

    grid_json = []
    for r in range(rows):
        row_items = []
        for c in range(cols):
            if mask[r][c]:
                row_items.append({"type": "input", "solution": digits[(r, c)]})
            else:
                a_val = across_map.get((r, c))
                d_val = down_map.get((r, c))
                if a_val is not None or d_val is not None:
                    cell_obj: dict = {"type": "clue"}
                    if a_val is not None:
                        cell_obj["across"] = a_val
                    if d_val is not None:
                        cell_obj["down"] = d_val
                    row_items.append(cell_obj)
                else:
                    row_items.append({"type": "block"})
        grid_json.append(row_items)

    return {
        "id": puzzle_id,
        "difficulty": difficulty,
        "rows": rows,
        "cols": cols,
        "grid": grid_json,
    }


def generate_kakuro_puzzle(
    puzzle_id: str,
    difficulty: str,
    rows: int,
    cols: int,
) -> dict:
    if rows in (6, 8):
        mask, digits = build_unique_board(rows)
        return format_kakuro_json(puzzle_id, difficulty, mask, digits)

    # For 10x10: assemble 4 independently proven-unique 5x5 rooms into one 10x10 grid!
    full_mask = [[False] * 10 for _ in range(10)]
    full_digits: dict[tuple[int, int], int] = {}

    for r_off, c_off in ((0, 0), (0, 5), (5, 0), (5, 5)):
        sub_mask, sub_digits = build_unique_board(5)
        for r in range(5):
            for c in range(5):
                if sub_mask[r][c]:
                    full_mask[r_off + r][c_off + c] = True
                    full_digits[(r_off + r, c_off + c)] = sub_digits[(r, c)]

    return format_kakuro_json(puzzle_id, difficulty, full_mask, full_digits)


def print_kakuro(data: dict, output_path: Path) -> None:
    print(f"\n{'=' * 40}", flush=True)
    print(
        f"Generated: {data['id']} "
        f"[{data['difficulty'].upper()} | {data['rows']}x{data['cols']}]",
        flush=True,
    )
    print(f"Saved to:  {output_path}", flush=True)
    print(f"{'-' * 40}", flush=True)
    for row in data["grid"]:
        tokens = []
        for cell in row:
            if cell["type"] == "block":
                tokens.append("  #  ")
            elif cell["type"] == "clue":
                d = cell.get("down", "-")
                a = cell.get("across", "-")
                tokens.append(f"{d:>2}\\{a:<2}")
            else:
                tokens.append("  .  ")
        print(" ".join(tokens), flush=True)
    print(f"{'=' * 40}", flush=True)


if __name__ == "__main__":
    print(
        f"Starting Kakuro puzzle generator ({PACK_COUNT}/pack, {DAILY_POOL_SIZE}/daily tier)...",
        flush=True,
    )

    root_dir = Path(__file__).resolve().parent.parent
    out_dir = root_dir / "assets" / "puzzles"
    daily_dir = out_dir / "daily"
    out_dir.mkdir(parents=True, exist_ok=True)
    daily_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes = load_existing_fingerprints([out_dir])
    print(f"Loaded {len(seen_hashes)} existing puzzle fingerprints.", flush=True)

    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"easy_{i:02d}.json"
        if file_path.exists():
            continue
        easy = generate_unique(
            seen_hashes, generate_kakuro_puzzle, f"easy_{i:02d}", "easy", rows=6, cols=6
        )
        file_path.write_text(json.dumps(easy, indent=2), encoding="utf-8")
        print_kakuro(easy, file_path)

    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"medium_{i:02d}.json"
        if file_path.exists():
            continue
        med = generate_unique(
            seen_hashes,
            generate_kakuro_puzzle,
            f"medium_{i:02d}",
            "medium",
            rows=8,
            cols=8,
        )
        file_path.write_text(json.dumps(med, indent=2), encoding="utf-8")
        print_kakuro(med, file_path)

    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"hard_{i:02d}.json"
        if file_path.exists():
            continue
        hard = generate_unique(
            seen_hashes,
            generate_kakuro_puzzle,
            f"hard_{i:02d}",
            "hard",
            rows=10,
            cols=10,
        )
        file_path.write_text(json.dumps(hard, indent=2), encoding="utf-8")
        print_kakuro(hard, file_path)

    daily_tiers = [
        ("daily_easy",   6,  6),
        ("daily_med",    8,  8),
        ("daily_hard",   10, 10),
        ("daily_expert", 10, 10),
    ]

    for prefix, r, c in daily_tiers:
        for i in range(1, DAILY_POOL_SIZE + 1):
            file_path = daily_dir / f"{prefix}_{i:02d}.json"
            if file_path.exists():
                continue
            daily = generate_unique(
                seen_hashes,
                generate_kakuro_puzzle,
                f"{prefix}_{i:02d}",
                "daily",
                rows=r,
                cols=c,
            )
            file_path.write_text(json.dumps(daily, indent=2), encoding="utf-8")
            print_kakuro(daily, file_path)

    total_files = PACK_COUNT * 3 + DAILY_POOL_SIZE * 4
    print(f"\nAll {total_files} Kakuro puzzles generated and saved successfully!", flush=True)