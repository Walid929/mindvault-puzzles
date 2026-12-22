import json
import random
from pathlib import Path
from puzzle_dedup import generate_unique, load_existing_fingerprints

PACK_COUNT = 30
DAILY_POOL_SIZE = 20


def segments_cross(a1, a2, b1, b2) -> bool:
    """Checks if two orthogonal segments (a1-a2 and b1-b2) cross strictly inside."""
    r1, c1 = a1
    r2, c2 = a2
    r3, c3 = b1
    r4, c4 = b2

    a_horiz = r1 == r2
    b_horiz = r3 == r4
    if a_horiz == b_horiz:
        return False

    if a_horiz:
        hr, hc_min, hc_max = r1, min(c1, c2), max(c1, c2)
        vc, vr_min, vr_max = c3, min(r3, r4), max(r3, r4)
    else:
        hr, hc_min, hc_max = r3, min(c3, c4), max(c3, c4)
        vc, vr_min, vr_max = c1, min(r1, r2), max(r1, r2)

    return (vr_min < hr < vr_max) and (hc_min < vc < hc_max)


def find_orthogonal_neighbors(islands: list[tuple[int, int]]):
    """Finds visible orthogonal neighbor pairs with no island in between."""
    island_set = set(islands)
    edges = []

    for i, (r1, c1) in enumerate(islands):
        # Look right
        for j, (r2, c2) in enumerate(islands):
            if r1 == r2 and c2 > c1:
                if not any((r1, cc) in island_set for cc in range(c1 + 1, c2)):
                    edges.append((i, j))
                break
        # Look down
        for j, (r2, c2) in enumerate(islands):
            if c1 == c2 and r2 > r1:
                if not any((rr, c1) in island_set for rr in range(r1 + 1, r2)):
                    edges.append((i, j))
                break

    return edges


def generate_network(size: int, target_islands: int):
    """Places non-adjacent islands and carves a connected non-crossing bridge network."""
    while True:
        islands: list[tuple[int, int]] = []
        candidates = [(r, c) for r in range(size) for c in range(size)]
        random.shuffle(candidates)

        for r, c in candidates:
            if len(islands) >= target_islands:
                break
            # Enforce at least 1 cell gap between orthogonal islands so bridges are visible
            if any(abs(r - ir) + abs(c - ic) <= 1 for ir, ic in islands):
                continue
            islands.append((r, c))

        if len(islands) < max(6, target_islands - 2):
            continue

        islands.sort()
        n = len(islands)
        raw_edges = find_orthogonal_neighbors(islands)
        if len(raw_edges) < n - 1:
            continue

        # Precompute crossing pairs
        crossing = {idx: set() for idx in range(len(raw_edges))}
        for i, (u1, v1) in enumerate(raw_edges):
            for j in range(i + 1, len(raw_edges)):
                u2, v2 = raw_edges[j]
                if segments_cross(islands[u1], islands[v1], islands[u2], islands[v2]):
                    crossing[i].add(j)
                    crossing[j].add(i)

        # Build a random spanning tree of non-crossing edges so all islands connect
        adj = {i: [] for i in range(n)}
        for edge_idx, (u, v) in enumerate(raw_edges):
            adj[u].append((v, edge_idx))
            adj[v].append((u, edge_idx))

        visited = {0}
        used_edges: dict[int, int] = {}  # edge_idx -> 1 or 2 bridges
        frontier = list(adj[0])
        random.shuffle(frontier)

        while frontier and len(visited) < n:
            nxt, e_idx = frontier.pop()
            if nxt in visited:
                continue
            if any(c_idx in used_edges for c_idx in crossing[e_idx]):
                continue
            visited.add(nxt)
            used_edges[e_idx] = random.choice([1, 2])
            for nb, nb_edge in adj[nxt]:
                if nb not in visited:
                    frontier.append((nb, nb_edge))
            random.shuffle(frontier)

        if len(visited) != n:
            continue

        # Add extra non-crossing edges for loops & richer deduction
        extra_indices = list(range(len(raw_edges)))
        random.shuffle(extra_indices)
        for e_idx in extra_indices:
            if e_idx in used_edges:
                continue
            if any(c_idx in used_edges for c_idx in crossing[e_idx]):
                continue
            if random.random() < 0.45:
                used_edges[e_idx] = random.choice([1, 2])

        # Compute island target values (1..8)
        degrees = [0] * n
        for e_idx, count in used_edges.items():
            u, v = raw_edges[e_idx]
            degrees[u] += count
            degrees[v] += count

        if any(d == 0 or d > 8 for d in degrees):
            continue

        return islands, raw_edges, crossing, degrees, used_edges


def has_unique_hashi_solution(
    islands, raw_edges, crossing, degrees, max_nodes: int = 15000
) -> bool:
    """Verifies that the island numbers admit exactly 1 connected bridge solution."""
    n = len(islands)
    m = len(raw_edges)
    incident = [[] for _ in range(n)]
    for e_idx, (u, v) in enumerate(raw_edges):
        incident[u].append(e_idx)
        incident[v].append(e_idx)

    min_b = [0] * m
    max_b = [2] * m
    solutions = 0
    nodes = 0
    aborted = False

    def is_single_component(final_b: list[int]) -> bool:
        adj = [[] for _ in range(n)]
        for e_idx, b in enumerate(final_b):
            if b > 0:
                u, v = raw_edges[e_idx]
                adj[u].append(v)
                adj[v].append(u)
        seen = {0}
        stack = [0]
        while stack:
            curr = stack.pop()
            for nb in adj[curr]:
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        return len(seen) == n

    def propagate() -> bool:
        changed = True
        while changed:
            changed = False
            for e in range(m):
                if min_b[e] > 0:
                    for c_e in crossing[e]:
                        if min_b[c_e] > 0:
                            return False
                        if max_b[c_e] > 0:
                            max_b[c_e] = 0
                            changed = True

            for i in range(n):
                target = degrees[i]
                low_sum = sum(min_b[e] for e in incident[i])
                high_sum = sum(max_b[e] for e in incident[i])
                if low_sum > target or high_sum < target:
                    return False

                for e in incident[i]:
                    other_low = low_sum - min_b[e]
                    other_high = high_sum - max_b[e]
                    new_min = max(min_b[e], target - other_high)
                    new_max = min(max_b[e], target - other_low)
                    if new_min > new_max:
                        return False
                    if new_min > min_b[e]:
                        min_b[e] = new_min
                        changed = True
                    if new_max < max_b[e]:
                        max_b[e] = new_max
                        changed = True
        return True

    def solve():
        nonlocal solutions, nodes, aborted, min_b, max_b
        if solutions >= 2 or aborted:
            return
        nodes += 1
        if nodes > max_nodes:
            aborted = True
            return

        if not propagate():
            return

        undecided = -1
        for e in range(m):
            if min_b[e] < max_b[e]:
                undecided = e
                break

        if undecided == -1:
            if is_single_component(min_b):
                solutions += 1
            return

        saved_min = min_b[:]
        saved_max = max_b[:]

        for val in range(saved_min[undecided], saved_max[undecided] + 1):
            min_b = saved_min[:]
            max_b = saved_max[:]
            min_b[undecided] = val
            max_b[undecided] = val
            solve()
            if solutions >= 2 or aborted:
                break

        min_b = saved_min
        max_b = saved_max

    solve()
    return not aborted and solutions == 1


def generate_hashi_puzzle(
    puzzle_id: str,
    difficulty: str,
    size: int,
    target_islands: int,
    max_nodes: int = 15000,
) -> dict:
    """Generates a uniquely solvable Hashi puzzle formatted for Flutter."""
    while True:
        islands, raw_edges, crossing, degrees, used_edges = generate_network(
            size, target_islands
        )
        if has_unique_hashi_solution(
            islands, raw_edges, crossing, degrees, max_nodes=max_nodes
        ):
            island_list = [
                {"id": idx, "row": r, "col": c, "target": degrees[idx]}
                for idx, (r, c) in enumerate(islands)
            ]
            solution_bridges = [
                {
                    "from": raw_edges[e_idx][0],
                    "to": raw_edges[e_idx][1],
                    "count": count,
                }
                for e_idx, count in sorted(used_edges.items())
            ]
            return {
                "id": puzzle_id,
                "difficulty": difficulty,
                "size": size,
                "islands": island_list,
                "solution": solution_bridges,
            }


def print_hashi(data: dict, output_path: Path) -> None:
    """Echoes the generated Hashi island layout in the terminal."""
    size = data["size"]
    grid = [["·"] * size for _ in range(size)]
    for isl in data["islands"]:
        grid[isl["row"]][isl["col"]] = str(isl["target"])

    print(f"\n{'=' * 40}", flush=True)
    print(
        f"Generated: {data['id']} "
        f"[{data['difficulty'].upper()} | {size}x{size} | {len(data['islands'])} islands]",
        flush=True,
    )
    print(f"Saved to:  {output_path}", flush=True)
    print(f"{'-' * 40}", flush=True)
    for row in grid:
        print("  " + " ".join(row), flush=True)
    print(f"{'=' * 40}", flush=True)


if __name__ == "__main__":
    print(
        f"Starting Hashi puzzle generator ({PACK_COUNT}/pack, {DAILY_POOL_SIZE}/daily tier)...",
        flush=True,
    )

    root_dir = Path(__file__).resolve().parent.parent
    out_dir = root_dir / "assets" / "hashi"
    daily_dir = out_dir / "daily"
    out_dir.mkdir(parents=True, exist_ok=True)
    daily_dir.mkdir(parents=True, exist_ok=True)

    seen_hashes = load_existing_fingerprints([out_dir])
    print(f"Loaded {len(seen_hashes)} existing puzzle fingerprints.", flush=True)

    # 1. Easy (7x7) pack
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"easy_{i:02d}.json"
        if file_path.exists():
            continue
        easy = generate_unique(
            seen_hashes,
            generate_hashi_puzzle,
            f"hashi_easy_{i:02d}",
            "easy",
            size=7,
            target_islands=10,
            max_nodes=12000,
        )
        file_path.write_text(json.dumps(easy, indent=2), encoding="utf-8")
        print_hashi(easy, file_path)

    # 2. Medium (9x9) pack
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"medium_{i:02d}.json"
        if file_path.exists():
            continue
        med = generate_unique(
            seen_hashes,
            generate_hashi_puzzle,
            f"hashi_medium_{i:02d}",
            "medium",
            size=9,
            target_islands=16,
            max_nodes=25000,
        )
        file_path.write_text(json.dumps(med, indent=2), encoding="utf-8")
        print_hashi(med, file_path)

    # 3. Hard (11x11) pack
    for i in range(1, PACK_COUNT + 1):
        file_path = out_dir / f"hard_{i:02d}.json"
        if file_path.exists():
            continue
        hard = generate_unique(
            seen_hashes,
            generate_hashi_puzzle,
            f"hashi_hard_{i:02d}",
            "hard",
            size=11,
            target_islands=22,
            max_nodes=45000,
        )
        file_path.write_text(json.dumps(hard, indent=2), encoding="utf-8")
        print_hashi(hard, file_path)

    # 4. Tiered Daily Challenge Pools
    # Gulf-week scaling: Sun & Mon = Easy | Tue & Wed = Med | Thu & Sat = Hard | Fri = Expert
    daily_tiers = [
        ("daily_easy",   7,  10, 12000),  # Sun & Mon
        ("daily_med",    9,  16, 25000),  # Tue & Wed
        ("daily_hard",   11, 22, 45000),  # Thu & Sat
        ("daily_expert", 11, 24, 55000),  # Fri
    ]

    for prefix, sz, count, m_nodes in daily_tiers:
        for i in range(1, DAILY_POOL_SIZE + 1):
            file_path = daily_dir / f"{prefix}_{i:02d}.json"
            if file_path.exists():
                continue
            daily = generate_unique(
                seen_hashes,
                generate_hashi_puzzle,
                f"hashi_{prefix}_{i:02d}",
                "daily",
                size=sz,
                target_islands=count,
                max_nodes=m_nodes,
            )
            file_path.write_text(json.dumps(daily, indent=2), encoding="utf-8")
            print_hashi(daily, file_path)

    total_files = PACK_COUNT * 3 + DAILY_POOL_SIZE * 4
    print(
        f"\nAll {total_files} Hashi puzzles generated and saved successfully!",
        flush=True,
    )