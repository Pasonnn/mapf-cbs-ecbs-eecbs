"""MDD (multi-valued decision diagram) and cardinal conflict check (ICBS).

A conflict is cardinal for an agent if all its paths of the current cost go through
it, so splitting there must raise that agent's cost. Only used to pick conflicts.
"""

from enum import IntEnum

from mapf.conflict import Conflict, ConflictKind
from mapf.constraints import ConstraintTable
from mapf.grid import Grid

Mdd = list[frozenset[int]]


class Cardinality(IntEnum):
    """Smaller value = higher priority."""

    CARDINAL = 0
    SEMI_CARDINAL = 1
    NON_CARDINAL = 2


def build_mdd(
    grid: Grid,
    start: int,
    goal: int,
    depth: int,
    constraints: ConstraintTable,
    heuristic: list[int],
) -> Mdd | None:
    """levels[t] = cells used at time t by some valid path of cost <= depth.

    Forward pass from the start, then a backward pass from the goal to keep only
    cells that really lead to it. None if there is no such path.
    """
    if constraints.is_vertex_forbidden(start, 0) or not 0 <= heuristic[start] <= depth:
        return None
    if constraints.latest_vertex_constraint_at(goal) > depth:
        return None  # can't stay on the goal after `depth`

    def allowed(cell: int, next_cell: int, t: int) -> bool:
        if constraints.is_vertex_forbidden(next_cell, t + 1):
            return False
        return next_cell == cell or not constraints.is_edge_forbidden(
            cell, next_cell, t
        )

    forward = [{start}]
    for t in range(depth):
        remaining = depth - (t + 1)
        layer = set()
        for cell in forward[t]:
            for next_cell in (cell, *grid.neighbors(cell)):
                if 0 <= heuristic[next_cell] <= remaining and allowed(
                    cell, next_cell, t
                ):
                    layer.add(next_cell)
        forward.append(layer)
    if goal not in forward[depth]:
        return None

    levels: list[set[int]] = [set() for _ in range(depth + 1)]
    levels[depth] = {goal}
    for t in range(depth - 1, -1, -1):
        for cell in forward[t]:
            if any(
                next_cell in levels[t + 1] and allowed(cell, next_cell, t)
                for next_cell in (cell, *grid.neighbors(cell))
            ):
                levels[t].add(cell)
    return [frozenset(level) for level in levels]


def is_forced(mdd: Mdd, cell: int, t: int) -> bool:
    """True if every path in the MDD is at `cell` at time t."""
    if t < len(mdd):
        return mdd[t] == {cell}
    return mdd[-1] == {cell}  # after the last level it just waits at the goal


def classify_conflict(conflict: Conflict, mdd_a: Mdd, mdd_b: Mdd) -> Cardinality:
    """Cardinal if both agents are forced through the conflict, semi if only one."""
    c = conflict
    if c.kind is ConflictKind.VERTEX:
        forced_a = is_forced(mdd_a, c.cell, c.t)
        forced_b = is_forced(mdd_b, c.cell, c.t)
    else:  # swap
        forced_a = is_forced(mdd_a, c.cell, c.t) and is_forced(mdd_a, c.cell2, c.t + 1)
        forced_b = is_forced(mdd_b, c.cell2, c.t) and is_forced(mdd_b, c.cell, c.t + 1)
    return Cardinality(2 - forced_a - forced_b)
