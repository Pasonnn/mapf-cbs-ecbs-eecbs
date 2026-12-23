"""WDG heuristic (Li et al., IJCAI 2019).

For each conflicting pair, delta = extra cost when the two are solved together.
h = min weighted vertex cover over these deltas, which never overestimates.
"""

from collections import defaultdict

EXACT_COMPONENT_LIMIT = 8  # bigger components use the greedy matching


def min_weight_vertex_cover(edges: dict[tuple[int, int], int]) -> int:
    """Min sum of x_v (x_v >= 0) such that x_i + x_j >= weight for every edge.

    Exact for small components, a lower bound otherwise, so h stays admissible.
    """
    adjacency: defaultdict[int, dict[int, int]] = defaultdict(dict)
    for (i, j), weight in edges.items():
        if weight > 0:
            adjacency[i][j] = max(weight, adjacency[i].get(j, 0))
            adjacency[j][i] = adjacency[i][j]

    total, seen = 0, set()
    for vertex in adjacency:
        if vertex in seen:
            continue
        component, stack = [], [vertex]  # DFS for one component
        seen.add(vertex)
        while stack:
            current = stack.pop()
            component.append(current)
            for neighbor in adjacency[current]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
        if len(component) <= EXACT_COMPONENT_LIMIT:
            total += _exact_cover(component, adjacency)
        else:
            total += _matching_lower_bound(component, adjacency)
    return total


def _exact_cover(component: list[int], adjacency) -> int:
    # branch and bound, highest degree first. x_v never needs to be more than its
    # heaviest edge.
    order = sorted(component, key=lambda v: -len(adjacency[v]))
    best = sum(max(adjacency[v].values()) for v in order)  # a valid starting answer
    value: dict[int, int] = {}

    def search(index: int, cost: int) -> None:
        nonlocal best
        if cost >= best:
            return
        if index == len(order):
            best = cost
            return
        vertex = order[index]
        # smallest x that satisfies the edges to vertices already assigned
        low = max(
            [w - value[u] for u, w in adjacency[vertex].items() if u in value] + [0]
        )
        for x in range(low, max(adjacency[vertex].values()) + 1):
            value[vertex] = x
            search(index + 1, cost + x)
        del value[vertex]

    search(0, 0)
    return best


def _matching_lower_bound(component: list[int], adjacency) -> int:
    # edges of a matching don't share vertices, so their weights just add up
    members = set(component)
    edges = sorted(
        ((w, i, j) for i in members for j, w in adjacency[i].items() if i < j),
        reverse=True,
    )
    used, bound = set(), 0
    for weight, i, j in edges:
        if i not in used and j not in used:
            used.update((i, j))
            bound += weight
    return bound
