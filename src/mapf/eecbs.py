"""Explicit Estimation CBS (EECBS; Li, Ruml, Koenig; AAAI 2021, arXiv:2010.01367).

Idea
    Like ECBS, the low level is focal search (:mod:`mapf.low_level_focal`) and every
    CT node ``N`` has ``cost(N)`` (SOC of its paths) and per-agent lower bounds
    ``LB_i``. The high level replaces ECBS's single FOCAL list with Explicit
    Estimation Search (EES, Thayer & Ruml 2011), which uses three orders over the
    same set of unexpanded nodes:

    - CLEANUP, by the admissible key ``lb(N) = max(sum LB_i + h(N), lb(parent))``.
      ``h`` is 0, or the WDG heuristic with ``--wdg``. ``LB = min lb`` over CLEANUP.
    - OPEN, by the inadmissible estimate ``f_hat(N) = cost(N) + h_hat(N)`` of the
      cost of the best solution below ``N``.
    - FOCAL, the OPEN nodes with ``f_hat(N) <= w * LB``, by ``d_hat(N)``, the
      estimated number of expansions still needed below ``N``.

    Node selection (the EES rule):

    1. the head of FOCAL if ``cost <= w * LB``  (looks closest to a solution),
    2. else the head of OPEN if ``cost <= w * LB``  (looks cheapest),
    3. else the head of CLEANUP  (raises ``LB``).

    The first conflict-free node selected is returned.

Online learning of h_hat and d_hat
    ``d(N)`` is the number of conflicts of ``N``. After each expansion with children,
    take the child ``C`` with the smallest ``cost + h`` and record the one-step
    errors ``eps_h = (cost(C) + h(C)) - (cost(N) + h(N))`` and
    ``eps_d = d(C) - (d(N) - 1)``. With their running means ``mean_h`` (clamped to
    ``>= 0``) and ``mean_d`` (clamped to ``<= 0.99``):

        d_hat(N) = d(N) / (1 - mean_d),   h_hat(N) = h(N) + mean_h * d_hat(N).

    A node's estimates are computed when it is inserted and are not refreshed later
    (a simplification; estimates only steer the search, never the bound).

Guarantee: ``cost(solution) <= w * C*``
    1. ``LB <= C*``: CLEANUP always contains a node ``N'`` whose constraints are
       satisfied by an optimal solution (complete branching). ``sum LB_i(N') + h(N')
       <= C*`` because each ``LB_i`` is at most agent ``i``'s optimal cost under
       ``N'`` and ``h`` is admissible; taking the max with the parent's key keeps it
       valid since adding constraints never lowers the optimum.
    2. Invariant ``cost(N) <= w * sum LB_i(N) <= w * lb(N)`` for every node: the low
       level returns ``cost_i <= w * LB_i``; children keep the parent's ``LB_i`` or
       a larger one; bypass only adopts a path that is not more expensive.
    3. So the CLEANUP head ``N`` has ``cost(N) <= w * lb(N) = w * LB``: rule 3 also
       satisfies ``cost <= w * LB``, and the returned node has
       ``cost <= w * LB <= w * C*``. The solver reports ``lb = LB``.

Enhancements (each switchable for ablation)
    ``prioritize_conflicts``: split cardinal before semi-cardinal before
        non-cardinal conflicts (MDDs, :mod:`mapf.mdd`); ties by earliest timestep.
    ``bypass``: when a child's new path for the constrained agent is not more
        expensive than the parent's and the child has fewer conflicts, adopt that
        path in the parent instead of branching (the path also satisfies the
        parent's constraints), and put the parent back into the queues.
    ``wdg``: ``h(N)`` is the WDG heuristic (:mod:`mapf.wdg`). Computing it also
        yields the optimal cost ``c_i`` of each agent in a conflicting pair, which
        tightens ``LB_i := max(LB_i, c_i)``.
"""

import time
from dataclasses import dataclass
from heapq import heappop, heappush

from mapf.cbs import CBSSolver, collect_constraints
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
from mapf.low_level_focal import (
    BOUND_EPS,
    ConflictAvoidanceTable,
    FocalResult,
    FocalSpaceTimeSearch,
)
from mapf.mdd import Cardinality, Mdd, build_mdd, classify_conflict
from mapf.stats import SolverResult, peak_memory_kb
from mapf.validator import validate_solution
from mapf.wdg import min_weight_vertex_cover

MAX_MEAN_D = 0.99
WDG_PAIR_MAX_EXPANSIONS = 64  # CT expansions allowed for one two-agent CBS
WDG_PAIR_TIMEOUT_S = 1.0


@dataclass(frozen=True)
class EECBSOptions:
    prioritize_conflicts: bool = False
    bypass: bool = False
    wdg: bool = False

    @property
    def label(self) -> str:
        """Short name for CSV rows: e.g. ``pc+bypass+wdg``; empty if none."""
        names = [
            name
            for name, enabled in (
                ("pc", self.prioritize_conflicts),
                ("bypass", self.bypass),
                ("wdg", self.wdg),
            )
            if enabled
        ]
        return "+".join(names)


class EECBSNode:
    __slots__ = (
        "parent", "constraint", "paths", "path_lbs", "cost", "conflicts", "h",
        "lb", "d_hat", "f_hat", "node_id", "version", "closed",
        "mdds", "optimal_costs", "deltas",
    )  # fmt: skip

    def __init__(self, parent, constraint, paths, path_lbs, conflicts, node_id):
        self.parent: EECBSNode | None = parent
        self.constraint: AgentConstraint | None = constraint
        self.paths: list[Path] = paths
        self.path_lbs: list[int] = path_lbs  # LB_i <= optimal cost of agent i here
        self.cost = sum(len(path) - 1 for path in paths)
        self.conflicts: list[Conflict] = conflicts
        self.h = 0  # admissible estimate added to sum LB_i (WDG or 0)
        self.lb = 0  # CLEANUP key, <= optimal SOC under this node's constraints
        self.d_hat = 0.0
        self.f_hat = 0.0
        self.node_id = node_id
        self.version = 0  # bumped when bypass changes the node; stale heap entries
        self.closed = False  # selected for expansion (until re-inserted by bypass)
        # Caches that depend only on the agent's constraints (MDD also on its path
        # cost); children inherit the entries of agents they do not replan.
        self.mdds: dict[int, Mdd | None] = {}
        self.optimal_costs: dict[int, int] = {}
        self.deltas: dict[tuple[int, int], int] = {}


class EECBSSolver:
    def __init__(
        self,
        instance: Instance,
        w: float,
        options: EECBSOptions | None = None,
        conflict_selection: ConflictSelection = ConflictSelection.EARLIEST,
    ) -> None:
        if w < 1.0:
            raise ValueError("w must be >= 1")
        self.instance = instance
        self.w = w
        self.options = options or EECBSOptions()
        self.conflict_selection = conflict_selection

    # ------------------------------------------------------------------ search --

    def solve(self, timeout_s: float) -> SolverResult:
        """Run EECBS until a w-suboptimal solution is found or ``timeout_s`` elapses."""
        start_time = time.perf_counter()
        result = SolverResult()
        stats = self._stats = result.stats
        instance, w = self.instance, self.w
        grid = instance.grid
        self._planners = [
            FocalSpaceTimeSearch(grid, agent.start, agent.goal)
            for agent in instance.agents
        ]
        self._optimal_planners: dict[int, SpaceTimeAStar] = {}
        self._error_sums = [0.0, 0.0]  # sums of one-step errors in h and d
        self._error_count = 0

        def finish() -> SolverResult:
            stats.runtime_s = time.perf_counter() - start_time
            stats.peak_mem_kb = peak_memory_kb()
            return result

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
        root = EECBSNode(
            None, None, root_paths, root_lbs, find_all_conflicts(root_paths), 0
        )
        stats.ct_generated = 1
        self._evaluate(root, floor=0)

        # One set of unexpanded nodes, three heaps over it (lazy deletion: an entry
        # is live only if its node is not closed and the versions match).
        cleanup: list = []  # (lb, id, version, node)
        open_list: list = []  # (f_hat, id, version, node)
        focal: list = []  # (d_hat, f_hat, id, version, node), f_hat <= bound
        outside_focal: list = []  # (f_hat, id, version, node), f_hat > bound
        lower_bound = root.lb
        bound = w * lower_bound + BOUND_EPS

        def live(entry) -> bool:
            node = entry[-1]
            return not node.closed and entry[-2] == node.version

        def insert(node: EECBSNode) -> None:
            heappush(cleanup, (node.lb, node.node_id, node.version, node))
            heappush(open_list, (node.f_hat, node.node_id, node.version, node))
            if node.f_hat <= bound:
                heappush(
                    focal, (node.d_hat, node.f_hat, node.node_id, node.version, node)
                )
            else:
                heappush(outside_focal, (node.f_hat, node.node_id, node.version, node))

        def head(heap: list):
            while heap and not live(heap[0]):
                heappop(heap)
            return heap[0][-1] if heap else None

        insert(root)
        while True:
            if time.perf_counter() - start_time > timeout_s:
                stats.timed_out = True
                break
            best_lb = head(cleanup)
            if best_lb is None:
                break  # every branch pruned: unsolvable
            if best_lb.lb > lower_bound:
                # LB never decreases (children's keys are floored by their parent's).
                lower_bound = best_lb.lb
                bound = w * lower_bound + BOUND_EPS
                while outside_focal and outside_focal[0][0] <= bound:
                    entry = heappop(outside_focal)
                    if live(entry):
                        node = entry[-1]
                        heappush(focal, (node.d_hat, *entry))

            limit = w * lower_bound + BOUND_EPS
            best_d_hat, best_f_hat = head(focal), head(open_list)
            if best_d_hat is not None and best_d_hat.cost <= limit:
                node = best_d_hat
            elif best_f_hat.cost <= limit:
                node = best_f_hat
            else:
                node = best_lb
            node.closed = True
            stats.ct_expanded += 1

            if not node.conflicts:
                stats.solved = True
                stats.soc = node.cost
                stats.lb = lower_bound
                stats.makespan = max(len(path) - 1 for path in node.paths)
                result.paths = list(node.paths)
                break
            self._expand(node, insert)

        if __debug__ and stats.solved:
            check = validate_solution(instance, result.paths)
            assert check.valid and check.sum_of_costs == stats.soc, (
                f"EECBS returned an invalid solution: {check.error}"
            )
            assert stats.soc <= w * stats.lb + BOUND_EPS, "w-bound violated"
        return finish()

    def _expand(self, node: EECBSNode, insert) -> None:
        conflict = self._choose_conflict(node)
        children: list[EECBSNode] = []
        for constraint in constraints_for_conflict(conflict):
            child = self._make_child(node, constraint)
            if child is None:
                continue
            agent = constraint.agent
            if (
                self.options.bypass
                and len(child.paths[agent]) <= len(node.paths[agent])
                and len(child.conflicts) < len(node.conflicts)
            ):
                self._adopt(node, child, agent)
                self._stats.bypasses += 1
                insert(node)  # back into the queues with its new version
                return
            children.append(child)

        for child in children:
            self._evaluate(child, floor=node.lb)
            insert(child)
        if children:
            best = min(children, key=lambda c: c.cost + c.h)
            self._error_sums[0] += (best.cost + best.h) - (node.cost + node.h)
            self._error_sums[1] += len(best.conflicts) - (len(node.conflicts) - 1)
            self._error_count += 1

    def _make_child(
        self, node: EECBSNode, constraint: AgentConstraint
    ) -> EECBSNode | None:
        """Child with ``constraint`` added and its agent replanned; None if no path."""
        agent = constraint.agent
        child = EECBSNode(node, constraint, [], [], [], -1)
        others = (path for other, path in enumerate(node.paths) if other != agent)
        low = self._run_low_level(
            agent, collect_constraints(child, agent), ConflictAvoidanceTable(others)
        )
        if not low.found:
            return None
        child.paths = list(node.paths)
        child.paths[agent] = low.path
        child.cost = node.cost - (len(node.paths[agent]) - 1) + (len(low.path) - 1)
        child.path_lbs = list(node.path_lbs)
        # More constraints never lower the optimum, so the parent's bound stays valid.
        child.path_lbs[agent] = max(low.lower_bound, node.path_lbs[agent])
        child.conflicts = self._conflicts_after_replan(
            node.conflicts, child.paths, agent
        )
        child.mdds = {a: m for a, m in node.mdds.items() if a != agent}
        child.optimal_costs = {
            a: c for a, c in node.optimal_costs.items() if a != agent
        }
        child.deltas = {p: d for p, d in node.deltas.items() if agent not in p}
        child.node_id = self._stats.ct_generated
        self._stats.ct_generated += 1
        return child

    def _adopt(self, node: EECBSNode, child: EECBSNode, agent: int) -> None:
        """Bypass: give ``node`` the child's path for ``agent`` (same constraints)."""
        node.paths[agent] = child.paths[agent]
        node.cost = child.cost
        node.conflicts = child.conflicts
        node.mdds.pop(agent, None)  # the path cost may have changed
        node.version += 1
        node.closed = False
        self._evaluate(node, floor=node.lb)  # LB_i, optimal costs, deltas unchanged

    @staticmethod
    def _conflicts_after_replan(old_conflicts, paths, agent) -> list[Conflict]:
        conflicts = [c for c in old_conflicts if agent not in (c.agent_a, c.agent_b)]
        for other in range(len(paths)):
            if other != agent:
                a, b = min(agent, other), max(agent, other)
                conflicts.extend(find_conflicts_between(a, paths[a], b, paths[b]))
        return conflicts

    def _evaluate(self, node: EECBSNode, floor: int) -> None:
        """Compute h, the CLEANUP key, and the learned estimates d_hat and f_hat."""
        num_conflicts = len(node.conflicts)
        node.h = self._wdg(node) if self.options.wdg and num_conflicts else 0
        node.lb = max(sum(node.path_lbs) + node.h, floor)
        count = max(self._error_count, 1)
        mean_h = max(0.0, self._error_sums[0] / count)
        mean_d = min(MAX_MEAN_D, self._error_sums[1] / count)
        node.d_hat = num_conflicts / (1.0 - mean_d)
        node.f_hat = node.cost + node.h + mean_h * node.d_hat

    def _run_low_level(
        self, agent: int, constraints: ConstraintTable, avoidance
    ) -> FocalResult:
        low = self._planners[agent].find_path(constraints, self.w, avoidance)
        self._stats.ll_calls += 1
        self._stats.ll_expanded += low.nodes_expanded
        self._stats.ll_generated += low.nodes_generated
        return low

    # ----------------------------------------------------- conflict priorities --

    def _choose_conflict(self, node: EECBSNode) -> Conflict:
        if not self.options.prioritize_conflicts:
            return choose_conflict(node.conflicts, self.conflict_selection)
        best, best_key = None, None
        for conflict in sorted(node.conflicts, key=lambda c: c.t):
            cardinality = classify_conflict(
                conflict,
                self._mdd(node, conflict.agent_a),
                self._mdd(node, conflict.agent_b),
            )
            if cardinality is Cardinality.CARDINAL:
                return conflict  # earliest cardinal conflict: cannot do better
            key = (cardinality, conflict.t)
            if best_key is None or key < best_key:
                best, best_key = conflict, key
        return best

    def _mdd(self, node: EECBSNode, agent: int) -> Mdd:
        if agent not in node.mdds:
            task = self.instance.agents[agent]
            node.mdds[agent] = build_mdd(
                self.instance.grid,
                task.start,
                task.goal,
                len(node.paths[agent]) - 1,
                collect_constraints(node, agent),
                self._planners[agent].heuristic,
            )
        mdd = node.mdds[agent]
        assert mdd is not None, "the agent's own path must lie in its MDD"
        return mdd

    # ----------------------------------------------------------------- WDG -------

    def _wdg(self, node: EECBSNode) -> int:
        pairs = sorted({(c.agent_a, c.agent_b) for c in node.conflicts})
        edges = {}
        for pair in pairs:
            if pair not in node.deltas:
                node.deltas[pair] = self._pair_delta(node, *pair)
            if node.deltas[pair] > 0:
                edges[pair] = node.deltas[pair]
        return min_weight_vertex_cover(edges)

    def _optimal_cost(self, node: EECBSNode, agent: int) -> int:
        """Optimal cost of ``agent`` under ``node``'s constraints; tightens LB_i."""
        if agent not in node.optimal_costs:
            if agent not in self._optimal_planners:
                task = self.instance.agents[agent]
                self._optimal_planners[agent] = SpaceTimeAStar(
                    self.instance.grid, task.start, task.goal
                )
            low = self._optimal_planners[agent].find_path(
                collect_constraints(node, agent)
            )
            self._stats.ll_calls += 1
            self._stats.ll_expanded += low.nodes_expanded
            # The node's own path satisfies its constraints, so a path exists.
            node.optimal_costs[agent] = len(low.path) - 1
        cost = node.optimal_costs[agent]
        node.path_lbs[agent] = max(node.path_lbs[agent], cost)
        return cost

    def _pair_delta(self, node: EECBSNode, i: int, j: int) -> int:
        """delta_ij = C*_ij - c_i - c_j, or 0 if the two-agent CBS hits its limit."""
        c_i, c_j = self._optimal_cost(node, i), self._optimal_cost(node, j)
        pair = Instance(
            self.instance.grid, [self.instance.agents[i], self.instance.agents[j]]
        )
        solver = CBSSolver(
            pair,
            base_constraints=[
                collect_constraints(node, i),
                collect_constraints(node, j),
            ],
        )
        joint = solver.solve(WDG_PAIR_TIMEOUT_S, max_expansions=WDG_PAIR_MAX_EXPANSIONS)
        self._stats.ll_calls += joint.stats.ll_calls
        self._stats.ll_expanded += joint.stats.ll_expanded
        if not joint.stats.solved:
            return 0
        return max(0, joint.stats.soc - c_i - c_j)
