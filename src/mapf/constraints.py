"""Constraints imposed on single agents by the high-level search.

Time convention:

- vertex constraint ``(cell, t)``: the agent must not be at ``cell`` at timestep t;
- edge constraint ``(from, to, t)``: the agent must not move from ``from`` (at t) to
  ``to`` (at t + 1). ``t`` is the *departure* time, matching the swap-conflict
  definition "a: u -> v and b: v -> u during t -> t + 1".
"""

from dataclasses import dataclass
from enum import Enum


class ConstraintKind(Enum):
    VERTEX = "vertex"
    EDGE = "edge"


@dataclass(frozen=True, slots=True)
class AgentConstraint:
    """A constraint attached to one agent, as stored in constraint-tree nodes."""

    agent: int
    kind: ConstraintKind
    cell: int  # vertex: forbidden cell; edge: origin cell
    t: int  # vertex: forbidden timestep; edge: departure timestep
    to_cell: int = -1  # edge only: destination cell

    @classmethod
    def vertex(cls, agent: int, cell: int, t: int) -> "AgentConstraint":
        return cls(agent, ConstraintKind.VERTEX, cell, t)

    @classmethod
    def edge(
        cls, agent: int, from_cell: int, to_cell: int, t: int
    ) -> "AgentConstraint":
        return cls(agent, ConstraintKind.EDGE, from_cell, t, to_cell)


class ConstraintTable:
    """All constraints of ONE agent, with O(1) average lookups for the low level."""

    def __init__(self) -> None:
        self._vertex: set[tuple[int, int]] = set()
        self._edge: set[tuple[int, int, int]] = set()
        self._latest_vertex_time: dict[int, int] = {}
        self.max_constraint_time = -1
        """Last timestep at which any constraint affects the agent; -1 if none."""

    def add_vertex(self, cell: int, t: int) -> None:
        self._vertex.add((cell, t))
        self._latest_vertex_time[cell] = max(self._latest_vertex_time.get(cell, -1), t)
        self.max_constraint_time = max(self.max_constraint_time, t)

    def add_edge(self, from_cell: int, to_cell: int, t: int) -> None:
        self._edge.add((from_cell, to_cell, t))
        # An edge constraint departing at t restricts the position at t + 1.
        self.max_constraint_time = max(self.max_constraint_time, t + 1)

    def add(self, constraint: AgentConstraint) -> None:
        """Add a high-level constraint; the caller filters by agent."""
        if constraint.kind is ConstraintKind.VERTEX:
            self.add_vertex(constraint.cell, constraint.t)
        else:
            self.add_edge(constraint.cell, constraint.to_cell, constraint.t)

    def is_vertex_forbidden(self, cell: int, t: int) -> bool:
        return (cell, t) in self._vertex

    def is_edge_forbidden(self, from_cell: int, to_cell: int, t: int) -> bool:
        return (from_cell, to_cell, t) in self._edge

    def latest_vertex_constraint_at(self, cell: int) -> int:
        """Latest timestep with a vertex constraint on ``cell``; -1 if none."""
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
