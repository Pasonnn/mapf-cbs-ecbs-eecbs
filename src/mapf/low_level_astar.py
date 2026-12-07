"""Space-time A*: the CBS low-level search for a single agent.

Idea
    Search the time-expanded graph whose states are ``(cell, t)``. From ``(c, t)``
    the agent reaches ``(c', t + 1)`` where ``c'`` is ``c`` (wait) or a passable
    neighbor, unless that violates vertex constraint ``(c', t + 1)`` or edge
    constraint ``(c -> c', t)``. Every step, including waiting, costs 1, so
    ``g(cell, t) = t`` for every path reaching that state.

    ``f = g + h`` with ``h(cell)`` the true BFS distance from ``cell`` to the goal on
    the static grid, precomputed once per agent. ``h`` is admissible and consistent
    (one step lowers it by at most 1, the step cost), so the first goal state popped
    has the smallest arrival time among all paths satisfying the constraints.

Goal condition
    Being at the goal is not enough. The agent stays at its goal forever after its
    last arrival, so if a vertex constraint ``(goal, T)`` exists and the agent
    arrives at ``t < T``, it would still be standing on the goal at ``T``. It must
    therefore leave and come back, so ``t`` is not its last arrival. A state
    ``(goal, t)`` is accepted only when ``t > T_goal``, the latest vertex constraint
    on this agent's goal (``t == T_goal`` is already forbidden). Without such a
    constraint ``T_goal = -1`` and any ``t >= 0`` is accepted.

Termination (horizon)
    Let ``T_c`` be the last timestep affected by any constraint. If any valid path
    exists, one exists with arrival ``<= H = T_c + number of passable cells``: take
    any valid path; if it arrives before ``T_c + 1`` we are done; otherwise, at
    ``T_c + 1`` the agent is at some cell from which the unconstrained BFS shortest
    path (at most ``#passable - 1`` steps) reaches the goal at a time ``> T_c >=
    T_goal``. The optimal path arrives no later, so pruning states with ``t > H``
    never loses it. Together with generating each ``(cell, t)`` once, the search
    space is finite and the search always stops, correctly reporting "no path".
    A goal in another connected component is rejected immediately.

Duplicate states
    Because ``g(cell, t) = t`` is fixed, the first time a state is generated it
    already has its best ``g``. Marking states as generated and skipping later
    duplicates is therefore exact and needs no decrease-key.

Tie-breaking
    Equal ``f``: prefer larger ``g`` (deeper nodes, closer to the goal), which
    usually reduces expansions. Still equal: prefer the earlier generated node, so
    results are deterministic.
"""

from dataclasses import dataclass
from heapq import heappop, heappush

from mapf.constraints import ConstraintTable
from mapf.grid import UNREACHABLE, Grid
from mapf.instance import Path


@dataclass
class LowLevelResult:
    path: Path | None  # ends at the last arrival at the goal; cost = len(path) - 1
    nodes_expanded: int = 0
    nodes_generated: int = 0

    @property
    def found(self) -> bool:
        return self.path is not None


class SpaceTimeAStar:
    """Low-level planner owned by one agent; caches that agent's heuristic."""

    def __init__(self, grid: Grid, start: int, goal: int) -> None:
        self.grid = grid
        self.start = start
        self.goal = goal
        self.heuristic = grid.bfs_distances_from(goal)

    def find_path(self, constraints: ConstraintTable) -> LowLevelResult:
        grid, goal, h = self.grid, self.goal, self.heuristic
        if h[self.start] == UNREACHABLE:
            return LowLevelResult(None)  # different connected component
        if constraints.is_vertex_forbidden(self.start, 0):
            return LowLevelResult(None)

        earliest_goal_time = constraints.latest_vertex_constraint_at(goal) + 1
        horizon = max(0, constraints.max_constraint_time) + grid.num_passable
        num_cells = grid.num_cells

        # Search nodes are stored in parallel lists indexed by node id.
        node_cell = [self.start]
        node_time = [0]
        node_parent = [-1]
        # Heap entries (f, -g, node_id): smallest f, then largest g, then oldest node.
        open_list = [(h[self.start], 0, 0)]
        generated = {self.start}  # state key = t * num_cells + cell
        expanded = 0

        while open_list:
            _, _, node_id = heappop(open_list)
            cell, t = node_cell[node_id], node_time[node_id]
            expanded += 1

            if cell == goal and t >= earliest_goal_time:
                path = [0] * (t + 1)
                while node_id != -1:
                    path[node_time[node_id]] = node_cell[node_id]
                    node_id = node_parent[node_id]
                return LowLevelResult(tuple(path), expanded, len(node_cell))
            if t >= horizon:
                continue  # see "Termination" in the module docstring

            next_t = t + 1
            for next_cell in (cell, *grid.neighbors(cell)):  # wait + moves
                if constraints.is_vertex_forbidden(next_cell, next_t):
                    continue
                if next_cell != cell and constraints.is_edge_forbidden(
                    cell, next_cell, t
                ):
                    continue
                key = next_t * num_cells + next_cell
                if key in generated:
                    continue
                generated.add(key)
                new_id = len(node_cell)
                node_cell.append(next_cell)
                node_time.append(next_t)
                node_parent.append(node_id)
                # h is finite: next_cell shares start's component, which holds goal.
                heappush(open_list, (next_t + h[next_cell], -next_t, new_id))

        return LowLevelResult(None, expanded, len(node_cell))  # OPEN exhausted
