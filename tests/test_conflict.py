"""Paths use open_3x3 cell indices (cell = y * 3 + x):

0 1 2
3 4 5
6 7 8
"""

import pytest

from mapf.conflict import (
    Conflict,
    ConflictKind,
    choose_conflict,
    constraints_for_conflict,
    find_all_conflicts,
    find_conflicts_between,
)
from mapf.constraints import ConstraintKind


def test_no_conflict_for_disjoint_paths() -> None:
    assert find_conflicts_between(0, (0, 1, 2), 1, (6, 7, 8)) == []


def test_vertex_conflict() -> None:
    assert find_conflicts_between(0, (3, 4, 5), 1, (1, 4, 7)) == [
        Conflict(ConflictKind.VERTEX, 0, 1, cell=4, t=1)
    ]


def test_swap_conflict() -> None:
    assert find_conflicts_between(0, (0, 1), 1, (1, 0)) == [
        Conflict(ConflictKind.EDGE, 0, 1, cell=0, t=0, cell2=1)
    ]


def test_following_is_not_a_conflict() -> None:
    assert find_conflicts_between(0, (1, 2), 1, (0, 1)) == []


def test_conflict_with_agent_parked_at_goal() -> None:
    # Agent 0 reaches goal 4 at t=1 and stays; agent 1 passes cell 4 at t=3.
    assert find_conflicts_between(0, (3, 4), 1, (2, 2, 5, 4, 3)) == [
        Conflict(ConflictKind.VERTEX, 0, 1, cell=4, t=3)
    ]


def test_find_all_and_choose_earliest() -> None:
    paths = [(3, 4, 5), (1, 4, 7), (8, 8, 8, 5)]  # 0-1 at t=1, 0-2 at t=3 (goal)
    conflicts = find_all_conflicts(paths)
    assert len(conflicts) == 2
    chosen = choose_conflict(conflicts)
    assert (chosen.t, chosen.agent_a, chosen.agent_b) == (1, 0, 1)


def test_choose_conflict_rejects_empty_list() -> None:
    with pytest.raises(ValueError):
        choose_conflict([])


def test_constraints_for_edge_conflict() -> None:
    first, second = constraints_for_conflict(
        Conflict(ConflictKind.EDGE, 2, 5, cell=10, t=7, cell2=11)
    )
    assert (first.agent, first.kind, first.cell, first.to_cell, first.t) == (
        2, ConstraintKind.EDGE, 10, 11, 7,
    )  # fmt: skip
    assert (second.agent, second.cell, second.to_cell, second.t) == (5, 11, 10, 7)


def test_constraints_for_vertex_conflict() -> None:
    first, second = constraints_for_conflict(
        Conflict(ConflictKind.VERTEX, 0, 1, cell=4, t=3)
    )
    assert first.kind is ConstraintKind.VERTEX
    assert (first.agent, first.cell, first.t) == (0, 4, 3)
    assert (second.agent, second.cell, second.t) == (1, 4, 3)
