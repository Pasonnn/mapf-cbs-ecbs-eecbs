"""open_3x3 cell indices (cell = y * 3 + x):

0 1 2
3 4 5
6 7 8
"""

from helpers import load_grid

from mapf.conflict import Conflict, ConflictKind
from mapf.constraints import ConstraintTable
from mapf.mdd import Cardinality, build_mdd, classify_conflict


def mdd_for(map_name: str, start: int, goal: int, depth: int, constraints=None):
    grid = load_grid(map_name)
    return build_mdd(
        grid,
        start,
        goal,
        depth,
        constraints or ConstraintTable(),
        grid.bfs_distances_from(goal),
    )


def test_straight_line_has_width_one() -> None:
    assert mdd_for("open_3x3.map", 3, 5, 2) == [{3}, {4}, {5}]


def test_diagonal_has_several_paths() -> None:
    mdd = mdd_for("open_3x3.map", 0, 8, 4)
    assert mdd[0] == {0} and mdd[4] == {8}
    assert mdd[2] == {2, 4, 6}  # three middle diagonal cells


def test_extra_depth_allows_waiting() -> None:
    # With one spare step the agent may wait anywhere along the corridor.
    mdd = mdd_for("corridor_5x1.map", 0, 4, 5)
    assert mdd[1] == {0, 1}
    assert mdd[5] == {4}


def test_constraints_remove_cells_and_can_empty_the_mdd() -> None:
    constraints = ConstraintTable()
    constraints.add_vertex(4, 1)
    assert mdd_for("open_3x3.map", 3, 5, 2, constraints) is None  # only path blocked
    mdd = mdd_for("open_3x3.map", 3, 5, 4, constraints)
    assert 4 not in mdd[1]


def test_goal_constraint_after_depth_means_no_mdd() -> None:
    constraints = ConstraintTable()
    constraints.add_vertex(4, 9)
    assert mdd_for("corridor_5x1.map", 0, 4, 4, constraints) is None


def test_classification() -> None:
    straight_a = mdd_for("open_3x3.map", 3, 5, 2)  # through the center at t=1
    straight_b = mdd_for("open_3x3.map", 1, 7, 2)
    center = Conflict(ConflictKind.VERTEX, 0, 1, cell=4, t=1)
    assert classify_conflict(center, straight_a, straight_b) is Cardinality.CARDINAL

    diagonal = mdd_for("open_3x3.map", 0, 8, 4)  # center is optional at t=2
    at_t2 = Conflict(ConflictKind.VERTEX, 0, 1, cell=4, t=2)
    parked = [frozenset({4})]  # agent parked on the center for ever
    assert classify_conflict(at_t2, diagonal, parked) is Cardinality.SEMI_CARDINAL
    assert classify_conflict(at_t2, diagonal, diagonal) is Cardinality.NON_CARDINAL


def test_edge_conflict_classification() -> None:
    a = mdd_for("corridor_5x1.map", 0, 4, 4)  # 0 1 2 3 4
    b = mdd_for("corridor_5x1.map", 4, 0, 4)  # 4 3 2 1 0
    swap = Conflict(ConflictKind.EDGE, 0, 1, cell=1, t=1, cell2=2)
    # a must move 1 -> 2 at t=1, but b is at 3 at t=1, not 2: forced only for a.
    assert classify_conflict(swap, a, b) is Cardinality.SEMI_CARDINAL
