"""Focal space-time search: the ECBS low level (Barer et al., SoCS 2014).

Idea
    Same state space, successors, constraints, goal condition, and horizon as
    :mod:`mapf.low_level_astar` (read its docstring first). The difference is which
    node is expanded next:

    - OPEN holds every generated, not yet expanded node; ``f_min`` is its smallest
      ``f = g + h``.
    - FOCAL is the part of OPEN with ``f <= w * f_min``. Among those, the search
      expands the node whose path has the FEWEST conflicts with the other agents'
      current paths (looked up in a conflict-avoidance table), breaking ties by
      smaller ``f``, then larger ``g``, then generation order.

    The agent may thus take a slightly longer path if it avoids other agents, which
    usually leaves far fewer conflicts for the high level to resolve.

Guarantee (bounded suboptimality per agent)
    Let ``C*`` be the optimal cost for this agent under its constraints.

    1. ``f_min <= C*`` at every moment before the search stops: OPEN always contains
       a node on some optimal path, and its ``f`` is at most ``C*`` because ``h`` is
       admissible. (Take an optimal path within the horizon and its first state that
       has not been expanded. Its predecessor was expanded, so the state was
       generated; it is still in OPEN, possibly as a copy with fewer conflicts, which
       has the same ``f`` because ``g(cell, t) = t``.)
    2. The returned goal node was taken from FOCAL, so its cost ``f = g`` satisfies
       ``cost <= w * f_min``.

    The search returns ``lower_bound = f_min`` at termination (the goal node itself
    is still counted in OPEN), so ``lower_bound <= C* <= cost <= w * lower_bound``.
    With ``w = 1`` the search is an A* that breaks ties by conflicts: optimal paths.

FOCAL maintenance
    ``f_min`` never decreases: a child's ``f`` is at least its parent's (consistent
    ``h``), and the parent's ``f`` is at least ``f_min``. Therefore the bound
    ``w * f_min`` only grows and no node ever has to leave FOCAL. Nodes with
    ``f > bound`` wait in a separate heap ordered by ``f``; whenever ``f_min``
    increases, those now within the bound are moved into FOCAL. Invariant: the
    live entries of FOCAL are exactly the OPEN nodes with ``f <= bound``.

Duplicate states
    ``g`` is fixed per state, so copies of a state differ only in conflict count. A
    new copy replaces the old one only if it has strictly fewer conflicts and the
    state has not been expanded yet; the old copy is marked dead (lazy deletion).
    Expanded states are never reopened. This affects path quality only, never the
    bound.

Floating point
    ``w * f_min`` is compared with a tolerance of ``BOUND_EPS`` so that, e.g.,
    ``1.1 * 10`` evaluating to ``11.000000000000002`` or ``10.999999999999998``
    does not change which integer costs are accepted.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from heapq import heappop, heappush

from mapf.constraints import ConstraintTable
from mapf.grid import UNREACHABLE, Grid
from mapf.instance import Path

BOUND_EPS = 1e-9


class ConflictAvoidanceTable:
    """Where the OTHER agents are, used to count conflicts of a candidate move.

    Covers vertex occupancy, agents parked at their goals after their path ends, and
    swaps. Counts are numbers of conflicting agents.
    """

    def __init__(self, paths: Iterable[Sequence[int]] = ()) -> None:
        self._vertex: Counter[tuple[int, int]] = Counter()  # (cell, t)
        self._edge: Counter[tuple[int, int, int]] = Counter()  # (from, to, t)
        self._parked: defaultdict[int, list[int]] = defaultdict(list)  # cell -> t
        for path in paths:
            self.add_path(path)

    def add_path(self, path: Sequence[int]) -> None:
        last = len(path) - 1
        for t in range(last):  # the last cell is covered by the parked entry
            self._vertex[(path[t], t)] += 1
            if path[t] != path[t + 1]:
                self._edge[(path[t], path[t + 1], t)] += 1
        self._parked[path[last]].append(last)  # occupies path[last] for all t >= last

    def vertex_conflicts(self, cell: int, t: int) -> int:
        """Other agents at ``cell`` at ``t`` (moving through it or parked on it)."""
        parked = sum(1 for since in self._parked.get(cell, ()) if t >= since)
        return self._vertex[(cell, t)] + parked

    def move_conflicts(self, cell: int, next_cell: int, t: int) -> int:
        """Conflicts created by moving ``cell`` (at t) -> ``next_cell`` (at t + 1)."""
        conflicts = self.vertex_conflicts(next_cell, t + 1)
        if next_cell != cell:
            conflicts += self._edge[(next_cell, cell, t)]  # someone moves the other way
        return conflicts


@dataclass
class FocalResult:
    path: Path | None  # ends at the last arrival at the goal; cost = len(path) - 1
    lower_bound: int = -1  # f_min of OPEN at termination; <= the optimal cost
    num_conflicts: int = 0  # conflicts of the path with the avoidance table
    nodes_expanded: int = 0
    nodes_generated: int = 0

    @property
    def found(self) -> bool:
        return self.path is not None


class FocalSpaceTimeSearch:
    """Low-level focal planner owned by one agent; caches its BFS heuristic."""

    def __init__(self, grid: Grid, start: int, goal: int) -> None:
        self.grid = grid
        self.start = start
        self.goal = goal
        self.heuristic = grid.bfs_distances_from(goal)

    def find_path(
        self,
        constraints: ConstraintTable,
        w: float,
        avoidance: ConflictAvoidanceTable | None = None,
    ) -> FocalResult:
        if w < 1.0:
            raise ValueError("w must be >= 1")
        avoidance = avoidance or ConflictAvoidanceTable()
        grid, goal, h, start = self.grid, self.goal, self.heuristic, self.start
        if h[start] == UNREACHABLE or constraints.is_vertex_forbidden(start, 0):
            return FocalResult(None)

        earliest_goal_time = constraints.latest_vertex_constraint_at(goal) + 1
        horizon = max(0, constraints.max_constraint_time) + grid.num_passable
        num_cells = grid.num_cells

        # Search nodes in parallel lists indexed by node id.
        node_cell: list[int] = []
        node_time: list[int] = []
        node_parent: list[int] = []
        node_conflicts: list[int] = []
        alive: list[bool] = []  # False once expanded or replaced by a better copy

        open_by_f: list[tuple[int, int]] = []  # (f, id): every OPEN node, for f_min
        focal: list[tuple[int, int, int, int]] = []  # (conflicts, f, -g, id)
        outside_focal: list[tuple[int, int]] = []  # (f, id): OPEN nodes, f > bound
        best_copy: dict[int, int] = {}  # state key -> id of its live copy
        expanded: set[int] = set()  # state keys (key = t * num_cells + cell)

        f_min = h[start]
        bound = w * f_min + BOUND_EPS

        def add_node(cell: int, t: int, parent: int, conflicts: int) -> None:
            node_id = len(node_cell)
            node_cell.append(cell)
            node_time.append(t)
            node_parent.append(parent)
            node_conflicts.append(conflicts)
            alive.append(True)
            best_copy[t * num_cells + cell] = node_id
            f = t + h[cell]
            heappush(open_by_f, (f, node_id))
            if f <= bound:
                heappush(focal, (conflicts, f, -t, node_id))
            else:
                heappush(outside_focal, (f, node_id))

        add_node(start, 0, -1, avoidance.vertex_conflicts(start, 0))
        expanded_count = 0

        while True:
            # f_min of OPEN, skipping dead entries.
            while open_by_f and not alive[open_by_f[0][1]]:
                heappop(open_by_f)
            if not open_by_f:
                return FocalResult(None, -1, 0, expanded_count, len(node_cell))
            if open_by_f[0][0] > f_min:
                f_min = open_by_f[0][0]  # f_min only grows (see docstring)
                bound = w * f_min + BOUND_EPS
                while outside_focal and outside_focal[0][0] <= bound:
                    f, node_id = heappop(outside_focal)
                    if alive[node_id]:
                        heappush(
                            focal,
                            (node_conflicts[node_id], f, -node_time[node_id], node_id),
                        )

            # The f_min node is alive and within the bound, so FOCAL has a live entry.
            node_id = heappop(focal)[3]
            while not alive[node_id]:
                node_id = heappop(focal)[3]
            alive[node_id] = False
            cell, t = node_cell[node_id], node_time[node_id]
            expanded.add(t * num_cells + cell)
            expanded_count += 1

            if cell == goal and t >= earliest_goal_time:
                path = [0] * (t + 1)
                conflicts = node_conflicts[node_id]
                while node_id != -1:
                    path[node_time[node_id]] = node_cell[node_id]
                    node_id = node_parent[node_id]
                # f_min was computed with this goal node still in OPEN.
                return FocalResult(
                    tuple(path), f_min, conflicts, expanded_count, len(node_cell)
                )
            if t >= horizon:
                continue

            next_t = t + 1
            for next_cell in (cell, *grid.neighbors(cell)):
                if constraints.is_vertex_forbidden(next_cell, next_t):
                    continue
                if next_cell != cell and constraints.is_edge_forbidden(
                    cell, next_cell, t
                ):
                    continue
                key = next_t * num_cells + next_cell
                if key in expanded:
                    continue
                conflicts = node_conflicts[node_id] + avoidance.move_conflicts(
                    cell, next_cell, t
                )
                previous = best_copy.get(key)
                if previous is not None:
                    if node_conflicts[previous] <= conflicts:
                        continue  # existing copy is at least as good
                    alive[previous] = False  # replaced by this better copy
                add_node(next_cell, next_t, node_id, conflicts)
