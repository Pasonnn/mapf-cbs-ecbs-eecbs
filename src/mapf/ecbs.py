"""Enhanced CBS (ECBS; Barer, Sharon, Stern, Felner; SoCS 2014).

Idea
    CBS with focal search at BOTH levels, returning a solution whose sum of costs is
    at most ``w`` times optimal (``w >= 1``).

    - Low level (:mod:`mapf.low_level_focal`): for agent ``i`` it returns a path of
      cost ``<= w * LB_i`` and a lower bound ``LB_i <= C*_i``, the optimal cost of
      ``i`` under the node's constraints. Among near-optimal paths it prefers those
      with fewer conflicts with the other agents' current paths.
    - High level: every CT node stores ``cost`` (SOC of its paths) and
      ``lb = sum of LB_i``. ``LB = min lb`` over OPEN. FOCAL holds the OPEN nodes
      with ``cost <= w * LB``; the node with the fewest conflicts is expanded next.

    Otherwise it is CBS: branch on a conflict (selection policy in
    :func:`mapf.conflict.choose_conflict`), replan only the constrained agent, prune
    a child whose agent has no path, and stop at the first conflict-free node popped.

Guarantee: ``cost(solution) <= w * C*``
    1. ``LB <= C*`` at every moment. Branching is complete (as in CBS), so OPEN
       always contains a node ``N`` whose constraints are satisfied by an optimal
       solution ``S*``. For ``N``, ``LB_i <= C*_i(N) <= cost of agent i in S*``
       (``S*``'s path for ``i`` satisfies ``N``'s constraints), so
       ``lb(N) <= SOC(S*) = C*`` and ``LB <= lb(N) <= C*``.
    2. The returned node came from FOCAL: ``cost <= w * LB <= w * C*``.

    The solver reports ``lb = LB`` at termination, so ``soc / lb`` is a proven upper
    bound on the true suboptimality. With ``w = 1`` it returns an optimal solution.

Lower bounds of children
    A child keeps its parent's ``LB_j`` for every agent ``j`` it does not replan. For
    the replanned agent it uses ``max(new LB_i, parent LB_i)``: adding a constraint
    can only raise ``C*_i``, so the parent's bound stays valid and the max is the
    tighter one. Hence ``lb(child) >= lb(parent)``, which makes ``LB`` non-decreasing
    and lets FOCAL be maintained like the low level's (nodes never leave FOCAL; nodes
    with ``cost > w * LB`` wait in a heap ordered by cost until the bound grows).

Conflict-avoidance table
    When agent ``i`` is (re)planned, the table holds the node's current paths of all
    other agents (at the root: the agents planned before ``i``).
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
        self.constraint = constraint  # constraint added at this node; None at root
        self.paths = paths
        self.path_lbs = path_lbs  # LB_i <= optimal cost of agent i here
        self.cost = sum(len(path) - 1 for path in paths)  # SOC
        self.lb = sum(path_lbs)  # <= optimal SOC under this node's constraints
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
        """Run ECBS until a w-suboptimal solution is found or ``timeout_s`` elapses."""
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

        # Root: plan agents one by one, avoiding the agents planned before.
        root_paths: list[Path] = []
        root_lbs: list[int] = []
        for agent in range(instance.num_agents):
            low = self._run_low_level(
                agent, ConstraintTable(), ConflictAvoidanceTable(root_paths)
            )
            if not low.found:
                return finish()  # a goal is unreachable: unsolvable
            root_paths.append(low.path)
            root_lbs.append(low.lower_bound)
        root = ECBSNode(
            None, None, root_paths, root_lbs, find_all_conflicts(root_paths), 0
        )
        stats.ct_generated = 1

        # OPEN = every generated, unexpanded node. Three heaps over it (lazy deletion):
        open_by_lb: list = []  # (lb, id, node): gives LB = min lb
        focal: list = []  # (#conflicts, cost, id, node): nodes with cost <= bound
        outside_focal: list = []  # (cost, id, node): nodes with cost > bound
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
                break  # every branch pruned: unsolvable
            if open_by_lb[0][0] > lower_bound:
                lower_bound = open_by_lb[0][0]  # LB never decreases (see docstring)
                bound = w * lower_bound + BOUND_EPS
                while outside_focal and outside_focal[0][0] <= bound:
                    cost, node_id, waiting = heappop(outside_focal)
                    heappush(focal, (len(waiting.conflicts), cost, node_id, waiting))

            # The min-lb node has cost <= w * lb, so FOCAL has an unexpanded entry.
            node = heappop(focal)[3]
            while node.expanded:
                node = heappop(focal)[3]
            node.expanded = True
            stats.ct_expanded += 1

            if not node.conflicts:
                stats.solved = True
                stats.soc = node.cost
                stats.lb = lower_bound  # computed with this node still in OPEN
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
        """Child of ``node`` with ``constraint`` added; None if no path exists."""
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

        paths = list(node.paths)  # copies references, not paths
        paths[agent] = low.path
        path_lbs = list(node.path_lbs)
        # More constraints never lower the optimum, so the parent's bound stays valid.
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
