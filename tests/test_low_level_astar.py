from helpers import data_path, load_grid

from mapf.constraints import ConstraintTable
from mapf.grid import Grid
from mapf.instance import AgentTask, Instance, load_instance
from mapf.low_level_astar import SpaceTimeAStar
from mapf.validator import validate_solution


def cost(path) -> int:
    return len(path) - 1


def assert_valid_single_path(grid: Grid, start: int, goal: int, path) -> None:
    check = validate_solution(Instance(grid, [AgentTask(start, goal)]), [path])
    assert check.valid, check.error
    assert check.sum_of_costs == cost(path)


def plan(map_name: str, start: int, goal: int, constraints=None):
    grid = load_grid(map_name)
    return grid, SpaceTimeAStar(grid, start, goal).find_path(
        constraints or ConstraintTable()
    )


def test_no_constraints_matches_bfs_for_all_pairs() -> None:
    grid = load_grid("tiny_6x4.map")
    free = [cell for cell in range(grid.num_cells) if grid.is_passable(cell)]
    for goal in free:
        distances = grid.bfs_distances_from(goal)
        for start in free:
            result = SpaceTimeAStar(grid, start, goal).find_path(ConstraintTable())
            assert result.found
            assert cost(result.path) == distances[start], (start, goal)
            assert_valid_single_path(grid, start, goal, result.path)


def test_matches_scen_optimal_length() -> None:
    instance = load_instance(data_path("tiny_6x4.map"), data_path("tiny_6x4.scen"), 3)
    for agent in instance.agents:
        planner = SpaceTimeAStar(instance.grid, agent.start, agent.goal)
        result = planner.find_path(ConstraintTable())
        assert cost(result.path) == int(agent.scen_optimal_length)


def test_start_equals_goal() -> None:
    _, result = plan("open_3x3.map", 4, 4)
    assert result.path == (4,)


def test_vertex_constraint_forces_wait_in_corridor() -> None:
    constraints = ConstraintTable()
    constraints.add_vertex(2, 2)
    grid, result = plan("corridor_5x1.map", 0, 4, constraints)
    assert cost(result.path) == 5  # no detour exists, so the agent waits once
    assert result.path[2] != 2
    assert_valid_single_path(grid, 0, 4, result.path)


def test_vertex_constraints_force_detour() -> None:
    # open_3x3, (0,1) -> (2,1). The center (1,1) is forbidden at t=1..10: waiting
    # costs 12, going around through the top or bottom row costs 4.
    grid = load_grid("open_3x3.map")
    start, goal, center = grid.cell_at(0, 1), grid.cell_at(2, 1), grid.cell_at(1, 1)
    constraints = ConstraintTable()
    for t in range(1, 11):
        constraints.add_vertex(center, t)
    result = SpaceTimeAStar(grid, start, goal).find_path(constraints)
    assert cost(result.path) == 4
    assert center not in result.path
    assert_valid_single_path(grid, start, goal, result.path)


def test_edge_constraint_is_respected() -> None:
    constraints = ConstraintTable()
    constraints.add_edge(1, 2, 1)  # forbid 1 -> 2 during t=1 -> 2
    grid, result = plan("corridor_5x1.map", 0, 4, constraints)
    assert cost(result.path) == 5
    assert not (result.path[1] == 1 and result.path[2] == 2)
    assert_valid_single_path(grid, 0, 4, result.path)


def test_edge_constraint_is_directional() -> None:
    constraints = ConstraintTable()
    constraints.add_edge(2, 1, 1)  # the opposite direction does not matter
    _, result = plan("corridor_5x1.map", 0, 4, constraints)
    assert cost(result.path) == 4


def test_goal_constraint_delays_last_arrival() -> None:
    # Unconstrained cost is 4. A constraint on the goal at t=10 forces the last
    # arrival to be >= 11: the agent may arrive early but must step off before t=10
    # and come back, so the optimal cost is exactly 11.
    constraints = ConstraintTable()
    constraints.add_vertex(4, 10)
    grid, result = plan("corridor_5x1.map", 0, 4, constraints)
    assert len(result.path) >= 11 + 1
    assert cost(result.path) == 11
    assert result.path[10] != 4
    assert_valid_single_path(grid, 0, 4, result.path)


def test_late_goal_constraint_still_terminates() -> None:
    grid = load_grid("open_3x3.map")
    constraints = ConstraintTable()
    constraints.add_vertex(grid.cell_at(2, 2), 50)
    planner = SpaceTimeAStar(grid, grid.cell_at(0, 0), grid.cell_at(2, 2))
    assert cost(planner.find_path(constraints).path) == 51


def test_no_path_across_wall() -> None:
    grid = load_grid("two_rooms_5x3.map")
    result = SpaceTimeAStar(grid, grid.cell_at(0, 0), grid.cell_at(4, 0)).find_path(
        ConstraintTable()
    )
    assert not result.found


def test_no_path_when_agent_is_trapped() -> None:
    # At t=1 both (0,0) and (1,0) are forbidden: the agent has nowhere to stand.
    constraints = ConstraintTable()
    constraints.add_vertex(0, 1)
    constraints.add_vertex(1, 1)
    _, result = plan("corridor_5x1.map", 0, 4, constraints)
    assert not result.found
    assert result.nodes_expanded > 0


def test_no_path_when_start_is_forbidden_at_time_zero() -> None:
    constraints = ConstraintTable()
    constraints.add_vertex(0, 0)
    _, result = plan("corridor_5x1.map", 0, 4, constraints)
    assert not result.found


def test_counts_expanded_nodes() -> None:
    _, result = plan("corridor_5x1.map", 0, 4)
    # Preferring larger g on equal f walks straight: exactly cells 0..4 expanded.
    assert result.nodes_expanded == 5
    assert result.nodes_generated >= result.nodes_expanded
