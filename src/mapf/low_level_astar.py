"""Space-time A* (CBS low level): shortest path for one agent under its constraints.

State = (cell, t), every action costs 1 so g = t, and h = BFS distance to goal.
The goal only counts after the last constraint on it, and we stop at a time
horizon so the search always ends.
"""

from dataclasses import dataclass
from heapq import heappop, heappush

from mapf.constraints import ConstraintTable
from mapf.grid import UNREACHABLE, Grid
from mapf.instance import Path


@dataclass
class LowLevelResult:
    path: Path | None  # None = no path. cost = len(path) - 1
    nodes_expanded: int = 0
    nodes_generated: int = 0

    @property
    def found(self) -> bool:
        return self.path is not None


class SpaceTimeAStar:
    """One planner per agent, so the BFS heuristic is only computed once."""

    def __init__(self, grid: Grid, start: int, goal: int) -> None:
        self.grid = grid
        self.start = start
        self.goal = goal
        self.heuristic = grid.bfs_distances_from(goal)

    def find_path(self, constraints: ConstraintTable) -> LowLevelResult:
        grid, goal, h = self.grid, self.goal, self.heuristic
        if h[self.start] == UNREACHABLE:
            return LowLevelResult(None)  # goal can't be reached at all
        if constraints.is_vertex_forbidden(self.start, 0):
            return LowLevelResult(None)

        # the agent stays on its goal, so it can only "finish" after the last
        # constraint on the goal cell
        earliest_goal_time = constraints.latest_vertex_constraint_at(goal) + 1
        # after the last constraint, a BFS path needs at most num_passable steps
        horizon = max(0, constraints.max_constraint_time) + grid.num_passable
        num_cells = grid.num_cells

        # search nodes: 3 lists indexed by node id (faster than objects)
        node_cell = [self.start]
        node_time = [0]
        node_parent = [-1]
        # (f, -g, id): on equal f prefer deeper nodes
        open_list = [(h[self.start], 0, 0)]
        generated = {self.start}  # key = t * num_cells + cell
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
                continue  # past the horizon, a better path exists if any

            next_t = t + 1
            for next_cell in (cell, *grid.neighbors(cell)):  # wait or move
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
                heappush(open_list, (next_t + h[next_cell], -next_t, new_id))

        return LowLevelResult(None, expanded, len(node_cell))  # no path
