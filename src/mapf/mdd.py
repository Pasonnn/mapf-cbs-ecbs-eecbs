"""Multi-valued decision diagrams (MDDs) and conflict classification.

MDD
    For one agent, a ``depth``, and the agent's constraints, the MDD lists for every
    timestep ``t <= depth`` the set of cells the agent can occupy at ``t`` on SOME
    constraint-respecting path that is at the goal at ``depth`` and can stay there
    (so every path in the MDD has cost at most ``depth``). ``levels[t]`` is that set.

    Built in two sweeps: forward from ``(start, 0)`` keeping cells that can still
    reach the goal in time (``h <= depth - t``) and respect vertex/edge constraints,
    then backward from ``(goal, depth)`` keeping only cells with a valid successor.

Cardinal conflicts (Boyarski et al., ICBS)
    Using the MDD at the agent's CURRENT path cost: if ``levels[t] == {v}``, every
    path of cost <= current cost is at ``v`` at ``t``, so forbidding ``(v, t)`` forces
    the agent's cost up. A conflict is

    - cardinal: true for both agents (both children cost more),
    - semi-cardinal: true for exactly one agent,
    - non-cardinal: true for neither.

    After ``depth`` the agent is parked at its goal in every path, so a conflict at a
    later timestep on the goal is cardinal for that agent. Classification only
    changes which conflict is split first; it never affects correctness or bounds.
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
    """MDD of all valid paths of cost <= ``depth``; None if there is no such path."""
    if constraints.is_vertex_forbidden(start, 0) or not 0 <= heuristic[start] <= depth:
        return None
    if constraints.latest_vertex_constraint_at(goal) > depth:
        return None  # the agent could not stay at its goal after ``depth``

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
    """True if every path in the MDD is at ``cell`` at timestep ``t``."""
    if t < len(mdd):
        return mdd[t] == {cell}
    return mdd[-1] == {cell}  # after the last level the agent is parked at its goal


def classify_conflict(conflict: Conflict, mdd_a: Mdd, mdd_b: Mdd) -> Cardinality:
    """Cardinality of ``conflict`` given the MDDs of ``agent_a`` and ``agent_b``."""
    c = conflict
    if c.kind is ConflictKind.VERTEX:
        forced_a = is_forced(mdd_a, c.cell, c.t)
        forced_b = is_forced(mdd_b, c.cell, c.t)
    else:  # a moves cell -> cell2, b moves cell2 -> cell during t -> t + 1
        forced_a = is_forced(mdd_a, c.cell, c.t) and is_forced(mdd_a, c.cell2, c.t + 1)
        forced_b = is_forced(mdd_b, c.cell2, c.t) and is_forced(mdd_b, c.cell, c.t + 1)
    return Cardinality(2 - forced_a - forced_b)
