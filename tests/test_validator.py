"""open_3x3 cell indices (cell = y * 3 + x):

0 1 2
3 4 5
6 7 8
"""

from helpers import make_instance

from mapf.validator import validate_solution


def test_accepts_valid_solution_and_computes_costs() -> None:
    # Agent 0: top row, cost 2. Agent 1: bottom row with one wait (cost 3) and two
    # trailing waits at its goal, which are not counted.
    instance = make_instance("open_3x3.map", [((0, 0), (2, 0)), ((0, 2), (2, 2))])
    check = validate_solution(instance, [(0, 1, 2), (6, 7, 7, 8, 8, 8)])
    assert check.valid, check.error
    assert check.sum_of_costs == 5
    assert check.makespan == 3


def test_leaving_and_returning_to_goal_counts_last_arrival() -> None:
    instance = make_instance("open_3x3.map", [((1, 1), (1, 1))])
    check = validate_solution(instance, [(4, 1, 4)])
    assert check.valid
    assert check.sum_of_costs == 2


def test_detects_vertex_conflict() -> None:
    instance = make_instance("open_3x3.map", [((0, 1), (2, 1)), ((1, 0), (1, 2))])
    check = validate_solution(instance, [(3, 4, 5), (1, 4, 7)])
    assert not check.valid
    assert "vertex conflict" in check.error
    assert check.sum_of_costs == -1


def test_detects_swap_conflict() -> None:
    instance = make_instance("open_3x3.map", [((0, 0), (1, 0)), ((1, 0), (0, 0))])
    check = validate_solution(instance, [(0, 1), (1, 0)])
    assert not check.valid
    assert "swap conflict" in check.error


def test_detects_conflict_with_agent_parked_at_goal() -> None:
    # Agent 0 sits on its goal (center) with a one-cell path; agent 1 crosses it.
    instance = make_instance("open_3x3.map", [((1, 1), (1, 1)), ((0, 1), (2, 1))])
    check = validate_solution(instance, [(4,), (3, 4, 5)])
    assert not check.valid
    assert "vertex conflict" in check.error


def test_detects_conflict_at_goal_after_arrival() -> None:
    # Agent 0 reaches goal 5 at t=2; agent 1 passes cell 5 at t=4.
    instance = make_instance("open_3x3.map", [((0, 1), (2, 1)), ((2, 0), (2, 2))])
    check = validate_solution(instance, [(3, 4, 5), (2, 2, 2, 2, 5, 8)])
    assert not check.valid
    assert "vertex conflict" in check.error


def test_detects_jump_move() -> None:
    instance = make_instance("open_3x3.map", [((0, 0), (2, 0))])
    check = validate_solution(instance, [(0, 2)])
    assert not check.valid
    assert "invalid move" in check.error


def test_detects_diagonal_move() -> None:
    instance = make_instance("open_3x3.map", [((0, 0), (1, 1))])
    assert not validate_solution(instance, [(0, 4)]).valid


def test_detects_wrap_around_move() -> None:
    # Cells 2 (x=2,y=0) and 3 (x=0,y=1) are consecutive indices but not adjacent.
    instance = make_instance("open_3x3.map", [((2, 0), (0, 1))])
    assert not validate_solution(instance, [(2, 3)]).valid


def test_detects_move_into_obstacle() -> None:
    instance = make_instance("tiny_6x4.map", [((1, 0), (1, 0))])  # (1,1) is a wall
    c = instance.grid.cell_at
    check = validate_solution(instance, [(c(1, 0), c(1, 1), c(1, 0))])
    assert not check.valid
    assert "blocked cell" in check.error


def test_detects_wrong_start_goal_or_missing_paths() -> None:
    instance = make_instance("open_3x3.map", [((0, 0), (2, 0))])
    assert not validate_solution(instance, [(1, 2)]).valid  # wrong start
    assert not validate_solution(instance, [(0, 1)]).valid  # wrong goal
    assert not validate_solution(instance, [()]).valid  # empty path
    assert not validate_solution(instance, []).valid  # missing path
