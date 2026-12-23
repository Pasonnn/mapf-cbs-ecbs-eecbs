"""Finding conflicts between paths and turning a conflict into 2 constraints."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from mapf.constraints import AgentConstraint


class ConflictKind(Enum):
    VERTEX = "vertex"
    EDGE = "edge"


@dataclass(frozen=True, slots=True)
class Conflict:
    """Conflict between agent_a < agent_b.

    vertex: both at `cell` at time t. edge (swap): a goes cell -> cell2 and
    b goes cell2 -> cell between t and t + 1.
    """

    kind: ConflictKind
    agent_a: int
    agent_b: int
    cell: int
    t: int
    cell2: int = -1


class ConflictSelection(Enum):
    """How we pick the conflict to split on."""

    EARLIEST = "earliest"  # smallest t


def find_conflicts_between(
    agent_a: int, path_a: Sequence[int], agent_b: int, path_b: Sequence[int]
) -> list[Conflict]:
    """All vertex and swap conflicts between two paths.

    The shorter path keeps waiting at its goal, so we also catch the case where
    the other agent runs into it after it arrived.
    """
    conflicts: list[Conflict] = []
    last_a, last_b = len(path_a) - 1, len(path_b) - 1
    # after the longer path ends nobody moves, no need to look further
    horizon = max(len(path_a), len(path_b))
    for t in range(horizon):
        a_now = path_a[min(t, last_a)]
        b_now = path_b[min(t, last_b)]
        if a_now == b_now:
            conflicts.append(Conflict(ConflictKind.VERTEX, agent_a, agent_b, a_now, t))
            continue  # can't be a swap too
        if t + 1 >= horizon:
            continue
        a_next = path_a[min(t + 1, last_a)]
        b_next = path_b[min(t + 1, last_b)]
        if a_now == b_next and b_now == a_next:
            conflicts.append(
                Conflict(ConflictKind.EDGE, agent_a, agent_b, a_now, t, a_next)
            )
    return conflicts


def find_all_conflicts(paths: Sequence[Sequence[int]]) -> list[Conflict]:
    """Check all pairs, O(k^2 * T). Only used at the root."""
    conflicts: list[Conflict] = []
    for a in range(len(paths)):
        for b in range(a + 1, len(paths)):
            conflicts.extend(find_conflicts_between(a, paths[a], b, paths[b]))
    return conflicts


def choose_conflict(
    conflicts: Sequence[Conflict],
    policy: ConflictSelection = ConflictSelection.EARLIEST,
) -> Conflict:
    """Pick the conflict to split on (list must not be empty)."""
    if not conflicts:
        raise ValueError("no conflicts to choose from")
    if policy is ConflictSelection.EARLIEST:
        # min() returns the first one on ties -> same result every run
        return min(conflicts, key=lambda conflict: conflict.t)
    raise ValueError(f"unknown conflict selection policy: {policy}")


def constraints_for_conflict(
    conflict: Conflict,
) -> tuple[AgentConstraint, AgentConstraint]:
    """Split a conflict into 2 constraints, one for each agent.

    Any valid solution satisfies at least one of them, so splitting never
    throws away a solution.
    """
    c = conflict
    if c.kind is ConflictKind.VERTEX:
        return (
            AgentConstraint.vertex(c.agent_a, c.cell, c.t),
            AgentConstraint.vertex(c.agent_b, c.cell, c.t),
        )
    return (
        AgentConstraint.edge(c.agent_a, c.cell, c.cell2, c.t),
        AgentConstraint.edge(c.agent_b, c.cell2, c.cell, c.t),
    )
