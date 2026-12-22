import itertools
import json
import random
from pathlib import Path
from puzzle_dedup import generate_unique, load_existing_fingerprints

PACK_COUNT = 30
DAILY_POOL_SIZE = 20


def eval_left_to_right(nums: tuple[int, ...], ops: tuple[str, ...]) -> int | None:
    """Evaluates `nums` and `ops` strictly left-to-right with exact integer division."""
    acc = nums[0]
    for op, val in zip(ops, nums[1:]):
        if op == "+":
            acc += val
        elif op == "-":
            acc -= val
        elif op == "×":
            acc *= val
        elif op == "÷":
            if val == 0 or acc % val != 0:
                return None
            acc //= val
    return acc


def generate_arrange_puzzle(
    puzzle_id: str,
    difficulty: str,
    num_rows: int,
    num_count: int,
    op_pool: list[str],
    num_range: tuple[int, int],
    max_solutions: int = 1,
) -> dict:
    """Finds `num_rows` distinct operator orders that yield valid targets."""
    all_op_orders = list(set(itertools.permutations(op_pool)))

    while True:
        base_divisor = random.choice([2, 3, 4])
        others = [
            x
            for x in range(num_range[0], num_range[1] + 1)
            if x != base_divisor
        ]
        numbers = sorted(
            [base_divisor] + random.sample(others, num_count - 1),
            reverse=True,
        )
        all_perms = list(set(itertools.permutations(numbers)))

        op_orders = all_op_orders[:]
        random.shuffle(op_orders)

        rows = []
        used_targets: set[int] = set()

        for ops in op_orders:
            result_to_perms: dict[int, list[tuple[int, ...]]] = {}
            for perm in all_perms:
                res = eval_left_to_right(perm, ops)
                if res is not None and 5 <= res <= 750:
                    result_to_perms.setdefault(res, []).append(perm)

            valid_candidates = [
                (tgt, perms[0])
                for tgt, perms in result_to_perms.items()
                if 1 <= len(perms) <= max_solutions and tgt not in used_targets
            ]

            if valid_candidates:
                tgt, sol_perm = random.choice(valid_candidates)
                used_targets.add(tgt)
                rows.append({
                    "target": tgt,
                    "operators": list(ops),
                    "solution": list(sol_perm),
                })
                if len(rows) == num_rows:
                    return {
                        "id": puzzle_id,
                        "difficulty": difficulty,
                        "numbers": numbers,
                        "rows": rows,
                    }


def print_arrange(data: dict, output_path: Path) -> None:
    print(f"\n{'=' * 48}", flush=True)
    print(
        f"Generated: {data['id']} "
        f"[{data['difficulty'].upper()} | {len(data['rows'])} rows × {len(data['numbers'])} nums]",
        flush=True,
    )
    print(f"Saved to:  {output_path}", flush=True)
    print(f"Numbers:   {data['numbers']}", flush=True)
    print(f"{'-' * 48}", flush=True)
    for r in data["rows"]:
        parts = []
        for op in r["operators"]:
            parts.append("[__]")
            parts.append(op)
        parts.append("[__]")
        print(
            f"  {r['target']:>3} = {' '.join(parts)}   (sol: {r['solution']})",
            flush=True,
        )
    print(f"{'=' * 48}", flush=True)


if __name__ == "__main__":
    print(
        f"Starting Arrange the Numbers generator ({PACK_COUNT}/pack, {DAILY_POOL_SIZE}/daily tier)...",
        flush=True,
    )

    root_dir = Path(__file__).resolve().parent.parent
    out_dir = root_dir / "assets" / "arrange"
    daily_dir = out_dir / "daily"
    out_dir.mkdir(parents=True, exist_ok=True)
    daily_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes = load_existing_fingerprints([out_dir])
    print(f"Loaded {len(seen_hashes)} existing puzzle fingerprints.", flush=True)

    # 1. Easy pack: 3 rows × 4 numbers (+, -, ×) — allow commutative pairs (max_solutions=2)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"easy_{i:02d}.json"
        if file_path.exists():
            continue
        easy = generate_unique(
            seen_hashes,
            generate_arrange_puzzle,
            f"arrange_easy_{i:02d}",
            "easy",
            num_rows=3,
            num_count=4,
            op_pool=["+", "-", "×"],
            num_range=(2, 16),
            max_solutions=2,
        )
        file_path.write_text(json.dumps(easy, indent=2), encoding="utf-8")
        print_arrange(easy, file_path)

    # 2. Medium pack: 3 rows × 5 numbers (+, -, ×, ÷ — unique solution)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"medium_{i:02d}.json"
        if file_path.exists():
            continue
        med = generate_unique(
            seen_hashes,
            generate_arrange_puzzle,
            f"arrange_medium_{i:02d}",
            "medium",
            num_rows=3,
            num_count=5,
            op_pool=["+", "-", "×", "÷"],
            num_range=(2, 25),
            max_solutions=1,
        )
        file_path.write_text(json.dumps(med, indent=2), encoding="utf-8")
        print_arrange(med, file_path)

    # 3. Hard pack: 4 rows × 5 numbers (+, -, ×, ÷ — unique solution)
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"hard_{i:02d}.json"
        if file_path.exists():
            continue
        hard = generate_unique(
            seen_hashes,
            generate_arrange_puzzle,
            f"arrange_hard_{i:02d}",
            "hard",
            num_rows=4,
            num_count=5,
            op_pool=["+", "-", "×", "÷"],
            num_range=(2, 32),
            max_solutions=1,
        )
        file_path.write_text(json.dumps(hard, indent=2), encoding="utf-8")
        print_arrange(hard, file_path)

    # 4. Gulf-week Daily Challenge Pools
    daily_tiers = [
        ("daily_easy",   3, 4, ["+", "-", "×"],      (2, 16), 2),  # Sun & Mon
        ("daily_med",    3, 5, ["+", "-", "×", "÷"], (2, 25), 1),  # Tue & Wed
        ("daily_hard",   4, 5, ["+", "-", "×", "÷"], (2, 32), 1),  # Thu & Sat
        ("daily_expert", 4, 5, ["+", "-", "×", "÷"], (2, 40), 1),  # Fri
    ]

    for prefix, r_cnt, n_cnt, ops, n_range, max_sol in daily_tiers:
        for i in range(1, DAILY_POOL_SIZE + 1):
            file_path = daily_dir / f"{prefix}_{i:02d}.json"
            if file_path.exists():
                continue
            daily = generate_unique(
                seen_hashes,
                generate_arrange_puzzle,
                f"arrange_{prefix}_{i:02d}",
                "daily",
                num_rows=r_cnt,
                num_count=n_cnt,
                op_pool=ops,
                num_range=n_range,
                max_solutions=max_sol,
            )
            file_path.write_text(json.dumps(daily, indent=2), encoding="utf-8")
            print_arrange(daily, file_path)

    total_files = PACK_COUNT * 3 + DAILY_POOL_SIZE * 4
    print(
        f"\nAll {total_files} Arrange the Numbers puzzles generated successfully!",
        flush=True,
    )