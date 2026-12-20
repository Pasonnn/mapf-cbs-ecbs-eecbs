"""Weighted dependency graph (WDG) heuristic.

Reference: Li, Felner, Boyarski, Ma, Koenig, IJCAI 2019.

Idea
    For a CT node, let ``c_i`` be agent ``i``'s optimal cost under the node's
    constraints and ``C*_ij`` the optimal SOC of agents ``i`` and ``j`` solved
    together (still under the node's constraints, ignoring all other agents). The
    edge weight ``delta_ij = C*_ij - c_i - c_j >= 0`` is how much the pair's costs must
    grow to avoid each other. Any solution below the node must give extra cost
    ``x_i >= 0`` to every agent with ``x_i + x_j >= delta_ij`` for every pair, so the
    minimum of ``sum x_i`` over such ``x`` (an edge-weighted minimum vertex cover,
    EWMVC) is an admissible estimate ``h`` of the cost to add on top of ``sum c_i``.

    Edges are computed only for pairs that currently conflict; omitting edges only
    lowers the EWMVC, so ``h`` stays admissible. ``C*_ij`` comes from a small
    two-agent CBS with a node limit; if the limit is hit, ``delta_ij = 0`` (trivially
    admissible).

EWMVC
    Solved exactly per connected component by depth-first branch and bound when the
    component has at most ``EXACT_COMPONENT_LIMIT`` vertices. Larger components use
    a greedy matching: for vertex-disjoint edges the constraints are independent, so
    ``sum delta`` over any matching is a valid lower bound.
"""

from collections import defaultdict

EXACT_COMPONENT_LIMIT = 8


def min_weight_vertex_cover(edges: dict[tuple[int, int], int]) -> int:
    """Minimum ``sum x_v`` (integers >= 0) with ``x_i + x_j >= w`` for every edge.

    Exact for components up to ``EXACT_COMPONENT_LIMIT`` vertices, otherwise a
    lower bound (greedy matching). Either way it never exceeds the true minimum.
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
        component, stack = [], [vertex]  # collect one connected component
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
    # Branch on vertices in decreasing degree. When a vertex is assigned, edges to
    # already-assigned neighbors force a minimum value; edges to later vertices are
    # enforced when those are assigned. No vertex ever needs more than its heaviest
    # incident edge.
    order = sorted(component, key=lambda v: -len(adjacency[v]))
    best = sum(max(adjacency[v].values()) for v in order)  # feasible: x_v = max edge
    value: dict[int, int] = {}

    def search(index: int, cost: int) -> None:
        nonlocal best
        if cost >= best:
            return
        if index == len(order):
            best = cost
            return
        vertex = order[index]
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
