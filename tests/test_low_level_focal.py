import random

import pytest
from helpers import load_grid

from mapf.constraints import ConstraintTable
from mapf.instance import AgentTask, Instance
from mapf.low_level_astar import SpaceTimeAStar
from mapf.low_level_focal import ConflictAvoidanceTable, FocalSpaceTimeSearch
from mapf.validator import validate_solution

EPS = 1e-9


def cost(path) -> int:
    return len(path) - 1


def assert_valid_single_path(grid, start, goal, path) -> None:
    check = validate_solution(Instance(grid, [AgentTask(start, goal)]), [path])
    assert check.valid, check.error


def respects(constraints_list, path) -> bool:
    """True if ``path`` violates none of the given (kind, ...) constraints."""

    def at(t):
        return path[min(t, len(path) - 1)]

    for constraint in constraints_list:
        if constraint[0] == "v":
            _, cell, t = constraint
            if at(t) == cell:
                return False
        else:
            _, from_cell, to_cell, t = constraint
            if at(t) == from_cell and at(t + 1) == to_cell:
                return False
    return True


# --- Conflict-avoidance table -------------------------------------------------------


def test_avoidance_table_counts_vertex_parked_and_swap() -> None:
    # open_3x3 indices: 0 1 2 / 3 4 5 / 6 7 8
    table = ConflictAvoidanceTable([(3, 4, 5), (1, 1)])
    assert table.vertex_conflicts(4, 1) == 1  # first path passes 4 at t=1
    assert table.vertex_conflicts(4, 2) == 0
    assert table.vertex_conflicts(5, 2) == 1  # arrives at its goal 5 at t=2 ...
    assert table.vertex_conflicts(5, 99) == 1  # ... and stays there forever
    assert table.vertex_conflicts(1, 0) == 1  # second path: waits on 1, then parked
    assert table.vertex_conflicts(1, 50) == 1
    assert table.move_conflicts(4, 3, 0) == 1  # swap with 3 -> 4 at t=0
    assert table.move_conflicts(0, 0, 5) == 0


# --- Same behavior as space-time A* when w = 1 ----------------------------------------


def test_w1_without_constraints_matches_bfs_for_all_pairs() -> None:
    grid = load_grid("tiny_6x4.map")
    free = [cell for cell in range(grid.num_cells) if grid.is_passable(cell)]
    for goal in free:
        distances = grid.bfs_distances_from(goal)
        for start in free:
            result = FocalSpaceTimeSearch(grid, start, goal).find_path(
                ConstraintTable(), 1.0
            )
            assert cost(result.path) == distances[start] == result.lower_bound


def test_goal_constraint_delays_last_arrival() -> None:
    constraints = ConstraintTable()
    constraints.add_vertex(4, 10)
    grid = load_grid("corridor_5x1.map")
    result = FocalSpaceTimeSearch(grid, 0, 4).find_path(constraints, 1.0)
    assert cost(result.path) == 11
    assert result.path[10] != 4
    assert_valid_single_path(grid, 0, 4, result.path)


def test_edge_constraint_is_respected() -> None:
    constraints = ConstraintTable()
    constraints.add_edge(1, 2, 1)
    grid = load_grid("corridor_5x1.map")
    result = FocalSpaceTimeSearch(grid, 0, 4).find_path(constraints, 1.5)
    assert not (result.path[1] == 1 and result.path[2] == 2)
    assert_valid_single_path(grid, 0, 4, result.path)


def test_no_path_across_wall_and_when_trapped() -> None:
    grid = load_grid("two_rooms_5x3.map")
    planner = FocalSpaceTimeSearch(grid, grid.cell_at(0, 0), grid.cell_at(4, 0))
    assert not planner.find_path(ConstraintTable(), 1.2).found

    constraints = ConstraintTable()
    constraints.add_vertex(0, 1)
    constraints.add_vertex(1, 1)
    corridor = FocalSpaceTimeSearch(load_grid("corridor_5x1.map"), 0, 4)
    assert not corridor.find_path(constraints, 2.0).found


def test_rejects_w_below_one() -> None:
    planner = FocalSpaceTimeSearch(load_grid("open_3x3.map"), 0, 8)
    with pytest.raises(ValueError):
        planner.find_path(ConstraintTable(), 0.9)


# --- Conflict avoidance within the bound ----------------------------------------------


def test_w_allows_detour_that_avoids_parked_agent() -> None:
    # open_3x3: another agent is parked on the center (1,1) forever. Our agent goes
    # (0,1) -> (2,1). The only cost-2 path crosses the center (1 conflict); the
    # conflict-free detour costs 4.
    grid = load_grid("open_3x3.map")
    start, goal, center = grid.cell_at(0, 1), grid.cell_at(2, 1), grid.cell_at(1, 1)
    avoidance = ConflictAvoidanceTable([(center,)])
    planner = FocalSpaceTimeSearch(grid, start, goal)

    tight = planner.find_path(ConstraintTable(), 1.0, avoidance)
    assert cost(tight.path) == 2  # w = 1 must stay optimal, conflict or not
    assert tight.num_conflicts == 1

    loose = planner.find_path(ConstraintTable(), 2.0, avoidance)  # bound 2 * 2 = 4
    assert cost(loose.path) == 4
    assert loose.num_conflicts == 0
    assert center not in loose.path
    assert loose.lower_bound == 2


def test_prefers_conflict_free_path_among_optimal_ones() -> None:
    # (0,0) -> (2,2) has several cost-4 paths; another agent passes the center at t=2.
    grid = load_grid("open_3x3.map")
    other = (grid.cell_at(1, 0), grid.cell_at(1, 0), grid.cell_at(1, 1))
    planner = FocalSpaceTimeSearch(grid, grid.cell_at(0, 0), grid.cell_at(2, 2))
    result = planner.find_path(ConstraintTable(), 1.0, ConflictAvoidanceTable([other]))
    assert cost(result.path) == 4
    assert result.num_conflicts == 0


# --- Bound property on random constraint sets -----------------------------------------


@pytest.mark.parametrize("w", [1.0, 1.01, 1.05, 1.1, 1.2, 1.5, 2.0])
def test_lower_bound_and_cost_bound_on_random_constraints(w: float) -> None:
    """lower_bound <= optimal (space-time A*) <= cost <= w * lower_bound."""
    grid = load_grid("tiny_6x4.map")
    free = [cell for cell in range(grid.num_cells) if grid.is_passable(cell)]
    rng = random.Random(int(w * 1000))
    for _ in range(60):
        start, goal = rng.sample(free, 2)
        constraints, raw = ConstraintTable(), []
        for _ in range(rng.randint(0, 12)):
            t = rng.randint(1, 12)
            if rng.random() < 0.6:
                cell = rng.choice(free)
                constraints.add_vertex(cell, t)
                raw.append(("v", cell, t))
            else:
                from_cell = rng.choice(free)
                neighbors = grid.neighbors(from_cell)
                if neighbors:
                    to_cell = rng.choice(neighbors)
                    constraints.add_edge(from_cell, to_cell, t)
                    raw.append(("e", from_cell, to_cell, t))
        other_paths = [tuple(rng.choice(free) for _ in range(rng.randint(1, 6)))]
        # Random "other" paths need not be valid moves; only their cells matter here.
        avoidance = ConflictAvoidanceTable(other_paths)

        optimal = SpaceTimeAStar(grid, start, goal).find_path(constraints)
        result = FocalSpaceTimeSearch(grid, start, goal).find_path(
            constraints, w, avoidance
        )
        assert result.found == optimal.found
        if not result.found:
            continue
        assert result.lower_bound <= cost(optimal.path) <= cost(result.path)
        assert cost(result.path) <= w * result.lower_bound + EPS
        assert respects(raw, result.path)
        assert_valid_single_path(grid, start, goal, result.path)
