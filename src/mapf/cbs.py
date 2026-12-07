"""Conflict-Based Search (Sharon, Stern, Felner, Sturtevant; AIJ 2015).

Idea
    Two levels:

    - The high level runs best-first search over a constraint tree (CT). Each CT node
      holds a constraint set, one path per agent (that agent's shortest path under
      its constraints), and its cost, the sum of costs (SOC) of those paths.
    - The low level (:mod:`mapf.low_level_astar`) finds an optimal path for ONE agent
      under its constraints.

    Pop the cheapest node from OPEN. If its paths have no conflict, it is the answer.
    Otherwise choose a conflict between agents ``a`` and ``b`` and create two
    children: one adds a constraint on ``a``, the other on ``b``; each child replans
    only the newly constrained agent.

Guarantee (optimal SOC)
    1. Branching is complete: any conflict-free solution satisfying a node's
       constraints satisfies the constraints of at least one child.
    2. ``cost(node) <=`` the SOC of every valid solution satisfying the node's
       constraints, because each path is optimal for its agent under them, and a
       child's cost is never below its parent's.

    With best-first order on cost, the first conflict-free node popped therefore has
    the optimal SOC, so ``lb = soc`` when CBS solves an instance. CBS cannot detect
    unsolvable instances by itself (the CT may be infinite); the timeout stops it.

CT node storage
    A node stores only its NEW constraint and a pointer to its parent instead of a
    full constraint list: equally simple, but O(1) extra memory per node instead of
    O(depth). The constraints of agent ``i`` are rebuilt by walking from the node to
    the root, O(depth), which is negligible next to the low-level call that follows.
    Paths are immutable tuples shared between parent and child: a child copies the
    parent's list of references and replaces only the replanned agent's entry.

Conflicts of a child (incremental)
    Only agent ``i``'s path changes, so the child's conflicts are the parent's
    conflicts not involving ``i`` plus the new conflicts between ``i`` and every other
    agent. This equals recomputing all conflicts from scratch.

OPEN order
    Lower cost first; ties prefer fewer conflicts (closer to a solution); remaining
    ties prefer the earlier generated node, so runs are deterministic.
"""

import time
from heapq import heappop, heappush

from mapf.conflict import (
    Conflict,
    ConflictSelection,
    choose_conflict,
    constraints_for_conflict,
    find_all_conflicts,
    find_conflicts_between,
)
from mapf.constraints import AgentConstraint, ConstraintTable
from mapf.instance import Instance, Path
from mapf.low_level_astar import SpaceTimeAStar
from mapf.stats import SolverResult, peak_memory_kb
from mapf.validator import validate_solution


class CTNode:
    __slots__ = ("parent", "constraint", "paths", "cost", "conflicts", "node_id")

    def __init__(
        self,
        parent: "CTNode | None",
        constraint: AgentConstraint | None,
        paths: list[Path],
        cost: int,
        conflicts: list[Conflict],
        node_id: int,
    ) -> None:
        self.parent = parent  # None at the root
        self.constraint = constraint  # constraint added at this node; None at root
        self.paths = paths
        self.cost = cost  # SOC = sum(len(path) - 1)
        self.conflicts = conflicts  # every conflict between this node's paths
        self.node_id = node_id  # generation order, for deterministic tie-breaking


def collect_constraints(
    node: CTNode, agent: int, base: ConstraintTable | None = None
) -> ConstraintTable:
    """Constraints of ``agent`` at ``node``: those on the path from node to root.

    ``base`` holds constraints the agent had before the search started (used when
    CBS solves a sub-problem of a larger search, e.g. for the WDG heuristic).
    Works for any node type with ``parent`` and ``constraint`` attributes.
    """
    table = base.copy() if base is not None else ConstraintTable()
    current: CTNode | None = node
    while current is not None:
        if current.constraint is not None and current.constraint.agent == agent:
            table.add(current.constraint)
        current = current.parent
    return table


class CBSSolver:
    def __init__(
        self,
        instance: Instance,
        conflict_selection: ConflictSelection = ConflictSelection.EARLIEST,
        base_constraints: list[ConstraintTable] | None = None,
    ) -> None:
        self.instance = instance
        self.conflict_selection = conflict_selection
        # Optional per-agent constraints that hold in every CT node (sub-problems).
        self.base_constraints = base_constraints or [
            ConstraintTable() for _ in instance.agents
        ]

    def solve(
        self, timeout_s: float, max_expansions: int | None = None
    ) -> SolverResult:
        """Run CBS until an optimal solution is found or ``timeout_s`` elapses.

        ``max_expansions`` optionally caps the number of CT expansions; hitting it
        leaves the instance unsolved (``timed_out`` stays False).
        """
        start_time = time.perf_counter()
        result = SolverResult()
        stats = result.stats
        instance = self.instance

        # One planner per agent; its BFS heuristic is computed here (counted in
        # runtime) and reused for every replan of that agent.
        planners = [
            SpaceTimeAStar(instance.grid, agent.start, agent.goal)
            for agent in instance.agents
        ]

        def run_low_level(agent: int, constraints: ConstraintTable) -> Path | None:
            low_level = planners[agent].find_path(constraints)
            stats.ll_calls += 1
            stats.ll_expanded += low_level.nodes_expanded
            stats.ll_generated += low_level.nodes_generated
            return low_level.path

        def finish() -> SolverResult:
            stats.runtime_s = time.perf_counter() - start_time
            stats.peak_mem_kb = peak_memory_kb()
            return result

        # Root: each agent's individually optimal path, no constraints.
        root_paths: list[Path] = []
        for agent in range(instance.num_agents):
            path = run_low_level(agent, self.base_constraints[agent].copy())
            if path is None:
                return finish()  # a goal is unreachable: unsolvable
            root_paths.append(path)
        root = CTNode(
            parent=None,
            constraint=None,
            paths=root_paths,
            cost=sum(len(path) - 1 for path in root_paths),
            conflicts=find_all_conflicts(root_paths),
            node_id=0,
        )
        stats.ct_generated = 1
        open_list = [(root.cost, len(root.conflicts), root.node_id, root)]

        while open_list:
            if time.perf_counter() - start_time > timeout_s:
                stats.timed_out = True
                break
            if max_expansions is not None and stats.ct_expanded >= max_expansions:
                break
            *_, node = heappop(open_list)
            stats.ct_expanded += 1

            if not node.conflicts:
                # First conflict-free node popped is optimal (see "Guarantee").
                stats.solved = True
                stats.soc = stats.lb = node.cost
                stats.makespan = max(len(path) - 1 for path in node.paths)
                result.paths = list(node.paths)
                break

            conflict = choose_conflict(node.conflicts, self.conflict_selection)
            for constraint in constraints_for_conflict(conflict):
                child = self._make_child(node, constraint, run_low_level, stats)
                if child is not None:
                    heappush(
                        open_list,
                        (child.cost, len(child.conflicts), child.node_id, child),
                    )

        if __debug__ and stats.solved:
            # Every returned solution must pass the independent validator.
            check = validate_solution(instance, result.paths)
            assert check.valid and check.sum_of_costs == stats.soc, (
                f"CBS returned an invalid solution: {check.error} "
                f"(soc={stats.soc}, validator soc={check.sum_of_costs})"
            )
        return finish()

    def _make_child(self, node, constraint, run_low_level, stats) -> CTNode | None:
        """Child of ``node`` with ``constraint`` added; None if no path exists."""
        agent = constraint.agent
        child = CTNode(node, constraint, [], 0, [], -1)
        new_path = run_low_level(
            agent, collect_constraints(child, agent, self.base_constraints[agent])
        )
        if new_path is None:
            return None  # the agent has no path under this constraint: prune

        child.paths = list(node.paths)  # copies references, not paths
        child.paths[agent] = new_path
        child.cost = node.cost - (len(node.paths[agent]) - 1) + (len(new_path) - 1)

        # Incremental conflicts: keep those not involving `agent`, recompute the rest.
        child.conflicts = [
            c for c in node.conflicts if c.agent_a != agent and c.agent_b != agent
        ]
        for other in range(len(child.paths)):
            if other != agent:
                a, b = min(agent, other), max(agent, other)  # keep agent_a < agent_b
                child.conflicts.extend(
                    find_conflicts_between(a, child.paths[a], b, child.paths[b])
                )

        child.node_id = stats.ct_generated
        stats.ct_generated += 1
        return child
