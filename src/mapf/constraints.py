"""Constraints that the high level puts on one agent.

vertex (cell, t): agent can't be at cell at time t.
edge (u, v, t): agent can't move u -> v between t and t + 1 (t = departure time).
"""

from dataclasses import dataclass
from enum import Enum


class ConstraintKind(Enum):
    VERTEX = "vertex"
    EDGE = "edge"


@dataclass(frozen=True, slots=True)
class AgentConstraint:
    """One constraint on one agent (what a CT node stores)."""

    agent: int
    kind: ConstraintKind
    cell: int  # vertex: the cell, edge: where the move starts
    t: int  # for edges this is the departure time
    to_cell: int = -1  # edge only

    @classmethod
    def vertex(cls, agent: int, cell: int, t: int) -> "AgentConstraint":
        return cls(agent, ConstraintKind.VERTEX, cell, t)

    @classmethod
    def edge(
        cls, agent: int, from_cell: int, to_cell: int, t: int
    ) -> "AgentConstraint":
        return cls(agent, ConstraintKind.EDGE, from_cell, t, to_cell)


class ConstraintTable:
    """All constraints of one agent. Lookups are set/dict, so O(1)."""

    def __init__(self) -> None:
        self._vertex: set[tuple[int, int]] = set()
        self._edge: set[tuple[int, int, int]] = set()
        self._latest_vertex_time: dict[int, int] = {}
        self.max_constraint_time = -1
        """Last time step touched by a constraint, -1 if there is none."""

    def add_vertex(self, cell: int, t: int) -> None:
        self._vertex.add((cell, t))
        self._latest_vertex_time[cell] = max(self._latest_vertex_time.get(cell, -1), t)
        self.max_constraint_time = max(self.max_constraint_time, t)

    def add_edge(self, from_cell: int, to_cell: int, t: int) -> None:
        self._edge.add((from_cell, to_cell, t))
        # the move ends at t + 1, so that is the last time it matters
        self.max_constraint_time = max(self.max_constraint_time, t + 1)

    def add(self, constraint: AgentConstraint) -> None:
        """Caller makes sure the constraint is for this agent."""
        if constraint.kind is ConstraintKind.VERTEX:
            self.add_vertex(constraint.cell, constraint.t)
        else:
            self.add_edge(constraint.cell, constraint.to_cell, constraint.t)

    def is_vertex_forbidden(self, cell: int, t: int) -> bool:
        return (cell, t) in self._vertex

    def is_edge_forbidden(self, from_cell: int, to_cell: int, t: int) -> bool:
        return (from_cell, to_cell, t) in self._edge

    def latest_vertex_constraint_at(self, cell: int) -> int:
        """Last time `cell` is forbidden (-1 if never). Used for the goal test."""
        return self._latest_vertex_time.get(cell, -1)

    def copy(self) -> "ConstraintTable":
        clone = ConstraintTable()
        clone._vertex = set(self._vertex)
        clone._edge = set(self._edge)
        clone._latest_vertex_time = dict(self._latest_vertex_time)
        clone.max_constraint_time = self.max_constraint_time
        return clone

    def __len__(self) -> int:
        return len(self._vertex) + len(self._edge)
