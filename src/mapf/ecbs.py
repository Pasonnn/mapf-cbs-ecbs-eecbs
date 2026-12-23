"""ECBS (Barer et al., 2014): CBS with focal search on both levels.

Each node has cost (SOC) and lb (sum of the agents' lower bounds), LB = min lb in OPEN.
We expand the node with fewest conflicts among cost <= w * LB.
LB <= optimal, so the answer costs at most w * optimal.
"""

import time
from heapq import heappop, heappush

from mapf.cbs import collect_constraints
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
from mapf.low_level_focal import (
    BOUND_EPS,
    ConflictAvoidanceTable,
    FocalResult,
    FocalSpaceTimeSearch,
)
from mapf.stats import SolverResult, SolverStats, peak_memory_kb
from mapf.validator import validate_solution


class ECBSNode:
    __slots__ = (
        "parent",
        "constraint",
        "paths",
        "path_lbs",
        "cost",
        "lb",
        "conflicts",
        "node_id",
        "expanded",
    )

    def __init__(
        self,
        parent: "ECBSNode | None",
        constraint: AgentConstraint | None,
        paths: list[Path],
        path_lbs: list[int],
        conflicts: list[Conflict],
        node_id: int,
    ) -> None:
        self.parent = parent  # None at the root
        self.constraint = constraint  # only the new constraint, None at root
        self.paths = paths
        self.path_lbs = path_lbs  # lower bound for each agent
        self.cost = sum(len(path) - 1 for path in paths)  # SOC
        self.lb = sum(path_lbs)
        self.conflicts = conflicts
        self.node_id = node_id
        self.expanded = False


class ECBSSolver:
    def __init__(
        self,
        instance: Instance,
        w: float,
        conflict_selection: ConflictSelection = ConflictSelection.EARLIEST,
    ) -> None:
        if w < 1.0:
            raise ValueError("w must be >= 1")
        self.instance = instance
        self.w = w
        self.conflict_selection = conflict_selection

    def solve(self, timeout_s: float) -> SolverResult:
        """Run until we find a solution with cost <= w * optimal, or time out."""
        start_time = time.perf_counter()
        result = SolverResult()
        stats = result.stats
        instance, w = self.instance, self.w
        planners = [
            FocalSpaceTimeSearch(instance.grid, agent.start, agent.goal)
            for agent in instance.agents
        ]
        self._planners, self._stats = planners, stats

        def finish() -> SolverResult:
            stats.runtime_s = time.perf_counter() - start_time
            stats.peak_mem_kb = peak_memory_kb()
            return result

        # root: plan agents one by one, each one avoids the ones before it
        root_paths: list[Path] = []
        root_lbs: list[int] = []
        for agent in range(instance.num_agents):
            low = self._run_low_level(
                agent, ConstraintTable(), ConflictAvoidanceTable(root_paths)
            )
            if not low.found:
                return finish()  # some goal is unreachable
            root_paths.append(low.path)
            root_lbs.append(low.lower_bound)
        root = ECBSNode(
            None, None, root_paths, root_lbs, find_all_conflicts(root_paths), 0
        )
        stats.ct_generated = 1

        # 3 heaps over OPEN, expanded nodes are skipped when popped (lazy delete)
        open_by_lb: list = []  # to get LB = min lb
        focal: list = []  # cost <= w * LB, sorted by number of conflicts
        outside_focal: list = []  # cost > w * LB, waiting for LB to grow
        lower_bound = root.lb
        bound = w * lower_bound + BOUND_EPS

        def insert(node: ECBSNode) -> None:
            heappush(open_by_lb, (node.lb, node.node_id, node))
            if node.cost <= bound:
                heappush(focal, (len(node.conflicts), node.cost, node.node_id, node))
            else:
                heappush(outside_focal, (node.cost, node.node_id, node))

        insert(root)
        while True:
            if time.perf_counter() - start_time > timeout_s:
                stats.timed_out = True
                break
            while open_by_lb and open_by_lb[0][2].expanded:
                heappop(open_by_lb)
            if not open_by_lb:
                break  # nothing left, no solution
            if open_by_lb[0][0] > lower_bound:
                # LB never goes down (child lb >= parent lb), so nodes only move
                # into FOCAL
                lower_bound = open_by_lb[0][0]
                bound = w * lower_bound + BOUND_EPS
                while outside_focal and outside_focal[0][0] <= bound:
                    cost, node_id, waiting = heappop(outside_focal)
                    heappush(focal, (len(waiting.conflicts), cost, node_id, waiting))

            # FOCAL can't be empty: the node with the smallest lb is in it
            node = heappop(focal)[3]
            while node.expanded:
                node = heappop(focal)[3]
            node.expanded = True
            stats.ct_expanded += 1

            if not node.conflicts:
                stats.solved = True
                stats.soc = node.cost
                stats.lb = lower_bound  # cost <= w * LB and LB <= optimal
                stats.makespan = max(len(path) - 1 for path in node.paths)
                result.paths = list(node.paths)
                break

            conflict = choose_conflict(node.conflicts, self.conflict_selection)
            for constraint in constraints_for_conflict(conflict):
                child = self._make_child(node, constraint)
                if child is not None:
                    insert(child)

        if __debug__ and stats.solved:
            check = validate_solution(instance, result.paths)
            assert check.valid and check.sum_of_costs == stats.soc, (
                f"ECBS returned an invalid solution: {check.error}"
            )
            assert stats.soc <= w * stats.lb + BOUND_EPS, "w-bound violated"
        return finish()

    def _run_low_level(
        self,
        agent: int,
        constraints: ConstraintTable,
        avoidance: ConflictAvoidanceTable,
    ) -> FocalResult:
        low = self._planners[agent].find_path(constraints, self.w, avoidance)
        self._stats.ll_calls += 1
        self._stats.ll_expanded += low.nodes_expanded
        self._stats.ll_generated += low.nodes_generated
        return low

    def _make_child(
        self, node: ECBSNode, constraint: AgentConstraint
    ) -> ECBSNode | None:
        """Same as CBS._make_child, plus the lower bounds and the avoidance table."""
        agent = constraint.agent
        stats: SolverStats = self._stats
        child = ECBSNode(node, constraint, [], [], [], -1)
        others = (path for other, path in enumerate(node.paths) if other != agent)
        low = self._run_low_level(
            agent,
            collect_constraints(child, agent),
            ConflictAvoidanceTable(others),
        )
        if not low.found:
            return None

        paths = list(node.paths)
        paths[agent] = low.path
        path_lbs = list(node.path_lbs)
        # a new constraint can't make the optimum smaller, so keep the larger bound
        path_lbs[agent] = max(low.lower_bound, node.path_lbs[agent])

        conflicts = [
            c for c in node.conflicts if c.agent_a != agent and c.agent_b != agent
        ]
        for other in range(len(paths)):
            if other != agent:
                a, b = min(agent, other), max(agent, other)
                conflicts.extend(find_conflicts_between(a, paths[a], b, paths[b]))

        child = ECBSNode(
            node, constraint, paths, path_lbs, conflicts, stats.ct_generated
        )
        stats.ct_generated += 1
        return child
