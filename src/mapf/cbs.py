"""CBS (Sharon et al., 2015). Optimal for sum of costs.

High level: best-first search on a constraint tree, always expand the cheapest node.
On a conflict, make 2 children, each adds a constraint to one agent and replans it.
Low level: space-time A* (low_level_astar.py).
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
        self.constraint = constraint  # only the new constraint, None at root
        self.paths = paths
        self.cost = cost  # SOC
        self.conflicts = conflicts
        self.node_id = node_id  # creation order, used to break ties


def collect_constraints(
    node: CTNode, agent: int, base: ConstraintTable | None = None
) -> ConstraintTable:
    """Get all constraints of `agent` by walking from `node` up to the root.

    `base` = constraints the agent already had before (only used by WDG).
    ECBS/EECBS nodes reuse this too, they also have parent + constraint.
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
        # extra constraints for every node, only set when WDG runs CBS on 2 agents
        self.base_constraints = base_constraints or [
            ConstraintTable() for _ in instance.agents
        ]

    def solve(
        self, timeout_s: float, max_expansions: int | None = None
    ) -> SolverResult:
        """Run until we find the optimal solution or hit the timeout.

        max_expansions is only used by WDG to cap the work per pair.
        """
        start_time = time.perf_counter()
        result = SolverResult()
        stats = result.stats
        instance = self.instance

        # one planner per agent so the BFS heuristic is reused (counted in runtime)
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

        # root: every agent takes its own shortest path, no constraints yet
        root_paths: list[Path] = []
        for agent in range(instance.num_agents):
            path = run_low_level(agent, self.base_constraints[agent].copy())
            if path is None:
                return finish()  # some goal is unreachable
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
                # cheapest node and no conflicts -> optimal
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
            # double check with the validator (skipped with python -O)
            check = validate_solution(instance, result.paths)
            assert check.valid and check.sum_of_costs == stats.soc, (
                f"CBS returned an invalid solution: {check.error} "
                f"(soc={stats.soc}, validator soc={check.sum_of_costs})"
            )
        return finish()

    def _make_child(self, node, constraint, run_low_level, stats) -> CTNode | None:
        """Make a child with one more constraint (None if the agent has no path)."""
        agent = constraint.agent
        child = CTNode(node, constraint, [], 0, [], -1)
        new_path = run_low_level(
            agent, collect_constraints(child, agent, self.base_constraints[agent])
        )
        if new_path is None:
            return None  # dead end, drop this child

        child.paths = list(node.paths)  # only copies references
        child.paths[agent] = new_path
        child.cost = node.cost - (len(node.paths[agent]) - 1) + (len(new_path) - 1)

        # other agents' conflicts are unchanged, only recheck the replanned agent
        child.conflicts = [
            c for c in node.conflicts if c.agent_a != agent and c.agent_b != agent
        ]
        for other in range(len(child.paths)):
            if other != agent:
                a, b = min(agent, other), max(agent, other)  # agent_a < agent_b
                child.conflicts.extend(
                    find_conflicts_between(a, child.paths[a], b, child.paths[b])
                )

        child.node_id = stats.ct_generated
        stats.ct_generated += 1
        return child
