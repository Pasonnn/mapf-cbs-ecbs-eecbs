"""Focal search, the ECBS low level (Barer et al., 2014).

Same states and goal test as low_level_astar, but among nodes with f <= w * f_min
(FOCAL) we expand the one with the fewest conflicts with other agents.
So cost <= w * lower_bound, and lower_bound = f_min <= optimal cost.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from heapq import heappop, heappush

from mapf.constraints import ConstraintTable
from mapf.grid import UNREACHABLE, Grid
from mapf.instance import Path

BOUND_EPS = 1e-9  # so 1.1 * 10 = 11.000000000000002 still accepts 11


class ConflictAvoidanceTable:
    """Positions of the other agents, to count how many conflicts a move makes."""

    def __init__(self, paths: Iterable[Sequence[int]] = ()) -> None:
        self._vertex: Counter[tuple[int, int]] = Counter()  # (cell, t)
        self._edge: Counter[tuple[int, int, int]] = Counter()  # (from, to, t)
        self._parked: defaultdict[int, list[int]] = defaultdict(list)  # cell -> t
        for path in paths:
            self.add_path(path)

    def add_path(self, path: Sequence[int]) -> None:
        last = len(path) - 1
        for t in range(last):  # last cell is handled by _parked
            self._vertex[(path[t], t)] += 1
            if path[t] != path[t + 1]:
                self._edge[(path[t], path[t + 1], t)] += 1
        self._parked[path[last]].append(last)  # stays there from t = last on

    def vertex_conflicts(self, cell: int, t: int) -> int:
        """How many other agents are at `cell` at time t."""
        parked = sum(1 for since in self._parked.get(cell, ()) if t >= since)
        return self._vertex[(cell, t)] + parked

    def move_conflicts(self, cell: int, next_cell: int, t: int) -> int:
        """Conflicts if we move cell -> next_cell between t and t + 1."""
        conflicts = self.vertex_conflicts(next_cell, t + 1)
        if next_cell != cell:
            conflicts += self._edge[(next_cell, cell, t)]  # swap
        return conflicts


@dataclass
class FocalResult:
    path: Path | None  # None = no path. cost = len(path) - 1
    lower_bound: int = -1  # f_min when we stopped, never above the optimal cost
    num_conflicts: int = 0  # conflicts with the other agents' paths
    nodes_expanded: int = 0
    nodes_generated: int = 0

    @property
    def found(self) -> bool:
        return self.path is not None


class FocalSpaceTimeSearch:
    """Same idea as SpaceTimeAStar: one per agent, heuristic computed once."""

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

        # same node storage as low_level_astar
        node_cell: list[int] = []
        node_time: list[int] = []
        node_parent: list[int] = []
        node_conflicts: list[int] = []
        alive: list[bool] = []  # False = expanded or replaced (lazy delete)

        open_by_f: list[tuple[int, int]] = []  # all of OPEN, only to get f_min
        focal: list[tuple[int, int, int, int]] = []  # (conflicts, f, -g, id)
        outside_focal: list[tuple[int, int]] = []  # in OPEN but f > bound
        best_copy: dict[int, int] = {}  # state key -> node id
        expanded: set[int] = set()  # key = t * num_cells + cell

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
            # drop dead entries to get the real f_min
            while open_by_f and not alive[open_by_f[0][1]]:
                heappop(open_by_f)
            if not open_by_f:
                return FocalResult(None, -1, 0, expanded_count, len(node_cell))
            if open_by_f[0][0] > f_min:
                # f_min never goes down (h is consistent), so nodes only ever
                # move into FOCAL, never out
                f_min = open_by_f[0][0]
                bound = w * f_min + BOUND_EPS
                while outside_focal and outside_focal[0][0] <= bound:
                    f, node_id = heappop(outside_focal)
                    if alive[node_id]:
                        heappush(
                            focal,
                            (node_conflicts[node_id], f, -node_time[node_id], node_id),
                        )

            # FOCAL can't be empty here: the f_min node itself is in it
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
                # cost <= w * f_min since the node came from FOCAL, and f_min <= opt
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
                        continue  # old copy is as good
                    alive[previous] = False  # same g, fewer conflicts -> replace
                add_node(next_cell, next_t, node_id, conflicts)
