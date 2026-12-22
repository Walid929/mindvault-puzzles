import hashlib
import json
import random
from pathlib import Path

PACK_COUNT = 30
DAILY_POOL_SIZE = 20

# 5x5 Linked Sums network matching the newspaper layout:
# 21 active node coordinates (4 dark hub blocks at (1,1), (1,3), (3,1), (3,3) are inactive)
INACTIVE_CELLS = {(1, 1), (1, 3), (3, 1), (3, 3)}
ACTIVE_COORDS = [
    (r, c)
    for r in range(5)
    for c in range(5)
    if (r, c) not in INACTIVE_CELLS
]
COORD_TO_ID = {coord: idx for idx, coord in enumerate(ACTIVE_COORDS)}

# 6 Target Lines (3 horizontal rows on even rows 0, 2, 4 + 3 vertical cols on even cols 0, 2, 4)
LINES = [
    [COORD_TO_ID[(0, c)] for c in range(5)],  # Top horizontal
    [COORD_TO_ID[(2, c)] for c in range(5)],  # Middle horizontal
    [COORD_TO_ID[(4, c)] for c in range(5)],  # Bottom horizontal
    [COORD_TO_ID[(r, 0)] for r in range(5)],  # Left vertical
    [COORD_TO_ID[(r, 2)] for r in range(5)],  # Center vertical
    [COORD_TO_ID[(r, 4)] for r in range(5)],  # Right vertical
]

# The 9 intersection/corner nodes where empty slots sit in the newspaper puzzle
PRIMARY_SLOT_COORDS = [
    (0, 0), (0, 2), (0, 4),
    (2, 0), (2, 2), (2, 4),
    (4, 0), (4, 2), (4, 4),
]
EXTRA_SLOT_COORDS = [(1, 2), (3, 2), (2, 1), (2, 3)]


def puzzle_fingerprint(puzzle_data: dict) -> str:
    """Creates a canonical SHA-256 hash of a puzzle's board/clues (ignoring its ID)."""
    canonical = {k: v for k, v in puzzle_data.items() if k != "id"}
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_existing_fingerprints(folders: list[Path]) -> set[str]:
    """Loads hashes of every existing puzzle across local & remote folders."""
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


def has_unique_linked_solution(
    given_values: dict[int, int],
    slot_ids: list[int],
    bank: list[int],
    line_targets: list[int],
) -> bool:
    """Verifies that `bank` fills `slot_ids` to satisfy all 6 `line_targets` uniquely."""
    n_slots = len(slot_ids)
    slot_pos = {node_id: idx for idx, node_id in enumerate(slot_ids)}
    used = [False] * len(bank)

    # Precompute current sum and remaining empty slots per line
    line_sums = [
        sum(given_values.get(nid, 0) for nid in line)
        for line in LINES
    ]
    line_rem = [
        sum(1 for nid in line if nid in slot_pos)
        for line in LINES
    ]
    node_to_lines = [
        [l_idx for l_idx, line in enumerate(LINES) if nid in line]
        for nid in slot_ids
    ]

    solutions = 0

    def solve(idx: int) -> None:
        nonlocal solutions
        if solutions >= 2:
            return
        if idx == n_slots:
            solutions += 1
            return

        avail = [bank[i] for i in range(len(bank)) if not used[i]]
        min_v = avail[0]
        max_v = avail[-1]
        lines_for_node = node_to_lines[idx]

        for i in range(len(bank)):
            if used[i]:
                continue
            val = bank[i]

            ok = True
            for l_idx in lines_for_node:
                new_s = line_sums[l_idx] + val
                rem = line_rem[l_idx] - 1
                tgt = line_targets[l_idx]
                if rem == 0 and new_s != tgt:
                    ok = False
                    break
                if rem > 0 and (
                    new_s + rem * min_v > tgt or new_s + rem * max_v < tgt
                ):
                    ok = False
                    break

            if not ok:
                continue

            used[i] = True
            for l_idx in lines_for_node:
                line_sums[l_idx] += val
                line_rem[l_idx] -= 1

            solve(idx + 1)

            used[i] = False
            for l_idx in lines_for_node:
                line_sums[l_idx] -= val
                line_rem[l_idx] += 1

            if solutions >= 2:
                return

    solve(0)
    return solutions == 1


def generate_linked_sums_puzzle(
    puzzle_id: str,
    difficulty: str,
    empty_count: int,
    num_range: tuple[int, int],
    seen_hashes: set[str],
) -> dict:
    """Generates a uniquely solvable, non-duplicate Linked Sums web puzzle."""
    while True:
        # Assign distinct numbers to all 21 active nodes
        values = random.sample(
            range(num_range[0], num_range[1] + 1), len(ACTIVE_COORDS)
        )
        line_targets = [
            sum(values[nid] for nid in line)
            for line in LINES
        ]

        if empty_count <= len(PRIMARY_SLOT_COORDS):
            chosen_coords = random.sample(PRIMARY_SLOT_COORDS, empty_count)
        else:
            extra_needed = empty_count - len(PRIMARY_SLOT_COORDS)
            chosen_coords = PRIMARY_SLOT_COORDS + random.sample(
                EXTRA_SLOT_COORDS, extra_needed
            )

        slot_ids = sorted(COORD_TO_ID[c] for c in chosen_coords)
        slot_set = set(slot_ids)
        given_values = {
            nid: values[nid]
            for nid in range(len(ACTIVE_COORDS))
            if nid not in slot_set
        }

        bank_sorted = sorted(values[nid] for nid in slot_ids)
        if has_unique_linked_solution(given_values, slot_ids, bank_sorted, line_targets):
            bank_shuffled = bank_sorted[:]
            random.shuffle(bank_shuffled)

            nodes_json = []
            for nid, (r, c) in enumerate(ACTIVE_COORDS):
                is_slot = nid in slot_set
                nodes_json.append({
                    "id": nid,
                    "row": r,
                    "col": c,
                    "isSlot": is_slot,
                    "given": None if is_slot else values[nid],
                    "solution": values[nid],
                })

            candidate = {
                "id": puzzle_id,
                "difficulty": difficulty,
                "lineTargets": line_targets,
                "lines": LINES,
                "nodes": nodes_json,
                "bank": bank_shuffled,
            }

            fp = puzzle_fingerprint(candidate)
            if fp in seen_hashes:
                continue
            seen_hashes.add(fp)
            return candidate


def print_linked_sums(data: dict, output_path: Path) -> None:
    print(f"\n{'=' * 48}", flush=True)
    print(
        f"Generated: {data['id']} "
        f"[{data['difficulty'].upper()} | {len(data['bank'])} slots | Targets {data['lineTargets']}]",
        flush=True,
    )
    print(f"Saved to:  {output_path}", flush=True)
    print(f"Bank:      {data['bank']}", flush=True)
    print(f"{'=' * 48}", flush=True)


if __name__ == "__main__":
    print(
        f"Starting Linked Sums generator ({PACK_COUNT}/pack, {DAILY_POOL_SIZE}/daily tier)...",
        flush=True,
    )

    root_dir = Path(__file__).resolve().parent.parent
    out_dir = root_dir / "assets" / "linked_sums"
    daily_dir = out_dir / "daily"
    out_dir.mkdir(parents=True, exist_ok=True)
    daily_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes = load_existing_fingerprints([out_dir])
    print(f"Loaded {len(seen_hashes)} existing puzzle fingerprints.", flush=True)

    # 1. Easy pack: 6 empty slots, 15 given nodes
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"easy_{i:02d}.json"
        if file_path.exists():
            continue
        easy = generate_linked_sums_puzzle(
            f"linked_easy_{i:02d}",
            "easy",
            empty_count=6,
            num_range=(2, 35),
            seen_hashes=seen_hashes,
        )
        file_path.write_text(json.dumps(easy, indent=2), encoding="utf-8")
        print_linked_sums(easy, file_path)

    # 2. Medium pack: 9 empty slots, 12 given nodes (exact newspaper layout)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"medium_{i:02d}.json"
        if file_path.exists():
            continue
        med = generate_linked_sums_puzzle(
            f"linked_medium_{i:02d}",
            "medium",
            empty_count=9,
            num_range=(2, 60),
            seen_hashes=seen_hashes,
        )
        file_path.write_text(json.dumps(med, indent=2), encoding="utf-8")
        print_linked_sums(med, file_path)

    # 3. Hard pack: 11 empty slots, 10 given nodes
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"hard_{i:02d}.json"
        if file_path.exists():
            continue
        hard = generate_linked_sums_puzzle(
            f"linked_hard_{i:02d}",
            "hard",
            empty_count=11,
            num_range=(3, 75),
            seen_hashes=seen_hashes,
        )
        file_path.write_text(json.dumps(hard, indent=2), encoding="utf-8")
        print_linked_sums(hard, file_path)

    # 4. Gulf-week Daily Challenge Pools
    daily_tiers = [
        ("daily_easy",   6,  (2, 35)),  # Sun & Mon
        ("daily_med",    9,  (2, 60)),  # Tue & Wed
        ("daily_hard",   11, (3, 75)),  # Thu & Sat
        ("daily_expert", 11, (5, 95)),  # Fri
    ]

    for prefix, e_cnt, n_range in daily_tiers:
        for i in range(1, DAILY_POOL_SIZE + 1):
            file_path = daily_dir / f"{prefix}_{i:02d}.json"
            if file_path.exists():
                continue
            daily = generate_linked_sums_puzzle(
                f"linked_{prefix}_{i:02d}",
                "daily",
                empty_count=e_cnt,
                num_range=n_range,
                seen_hashes=seen_hashes,
            )
            file_path.write_text(json.dumps(daily, indent=2), encoding="utf-8")
            print_linked_sums(daily, file_path)

    total_files = PACK_COUNT * 3 + DAILY_POOL_SIZE * 4
    print(f"\nAll {total_files} Linked Sums puzzles generated successfully!", flush=True)