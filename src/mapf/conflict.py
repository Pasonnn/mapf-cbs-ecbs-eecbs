"""Conflict detection, conflict selection, and branching constraints."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from mapf.constraints import AgentConstraint


class ConflictKind(Enum):
    VERTEX = "vertex"
    EDGE = "edge"


@dataclass(frozen=True, slots=True)
class Conflict:
    """A conflict between ``agent_a`` and ``agent_b`` (``agent_a < agent_b``).

    Vertex: both agents are at ``cell`` at timestep ``t``.
    Edge: ``agent_a`` moves ``cell -> cell2`` while ``agent_b`` moves
    ``cell2 -> cell`` during ``t -> t + 1``.
    """

    kind: ConflictKind
    agent_a: int
    agent_b: int
    cell: int
    t: int
    cell2: int = -1


class ConflictSelection(Enum):
    """Policy for choosing which conflict to branch on (kept separate for ablation)."""

    EARLIEST = "earliest"  # baseline: smallest timestep


def find_conflicts_between(
    agent_a: int, path_a: Sequence[int], agent_b: int, path_b: Sequence[int]
) -> list[Conflict]:
    """Every vertex and swap conflict between two paths.

    The shorter path is extended by waiting at its last cell (the goal), so conflicts
    with an agent that has already arrived and is parked at its goal are found.
    """
    conflicts: list[Conflict] = []
    last_a, last_b = len(path_a) - 1, len(path_b) - 1
    # From max(len) - 1 on, both agents stand still, so later timesteps add nothing.
    horizon = max(len(path_a), len(path_b))
    for t in range(horizon):
        a_now = path_a[min(t, last_a)]
        b_now = path_b[min(t, last_b)]
        if a_now == b_now:
            conflicts.append(Conflict(ConflictKind.VERTEX, agent_a, agent_b, a_now, t))
            continue  # same cell, so it cannot also be a swap at this t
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
    """Every conflict between every pair of agents, O(k^2 * T)."""
    conflicts: list[Conflict] = []
    for a in range(len(paths)):
        for b in range(a + 1, len(paths)):
            conflicts.extend(find_conflicts_between(a, paths[a], b, paths[b]))
    return conflicts


def choose_conflict(
    conflicts: Sequence[Conflict],
    policy: ConflictSelection = ConflictSelection.EARLIEST,
) -> Conflict:
    """Pick the conflict to branch on. ``conflicts`` must not be empty."""
    if not conflicts:
        raise ValueError("no conflicts to choose from")
    if policy is ConflictSelection.EARLIEST:
        # min() keeps the first of equal timesteps, so the choice is deterministic.
        return min(conflicts, key=lambda conflict: conflict.t)
    raise ValueError(f"unknown conflict selection policy: {policy}")


def constraints_for_conflict(
    conflict: Conflict,
) -> tuple[AgentConstraint, AgentConstraint]:
    """The two branching constraints: one forbids ``agent_a``, one ``agent_b``.

    Vertex ``(cell, t)``: both agents are forbidden from ``cell`` at ``t``.
    Edge: ``agent_a`` may not move ``cell -> cell2`` at ``t`` and ``agent_b`` may not
    move ``cell2 -> cell`` at ``t``. Every conflict-free solution satisfies at least
    one of the two, so branching never discards a solution.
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
