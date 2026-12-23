"""EECBS (Li, Ruml, Koenig, AAAI 2021): ECBS with Explicit Estimation Search.

High level keeps 3 lists: CLEANUP by lb, OPEN by f_hat, FOCAL by d_hat (estimates
learned online). Every expanded node has cost <= w * LB, so the bound still holds.
Optional: conflict priority (MDD), bypass, and the WDG heuristic.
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

MAX_MEAN_D = 0.99  # keeps 1 - mean_d > 0
WDG_PAIR_MAX_EXPANSIONS = 64  # limit for the small CBS run on each pair
WDG_PAIR_TIMEOUT_S = 1.0


@dataclass(frozen=True)
class EECBSOptions:
    prioritize_conflicts: bool = False
    bypass: bool = False
    wdg: bool = False

    @property
    def label(self) -> str:
        """Name for the CSV, e.g. "pc+bypass+wdg" ("" if nothing is on)."""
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
        self.path_lbs: list[int] = path_lbs  # lower bound for each agent
        self.cost = sum(len(path) - 1 for path in paths)
        self.conflicts: list[Conflict] = conflicts
        self.h = 0  # WDG value, 0 if WDG is off
        self.lb = 0  # sum(path_lbs) + h, the CLEANUP key
        self.d_hat = 0.0
        self.f_hat = 0.0
        self.node_id = node_id
        self.version = 0  # +1 on bypass, so old heap entries become invalid
        self.closed = False
        # caches, a child copies them except for the agent it replanned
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

    def solve(self, timeout_s: float) -> SolverResult:
        """Run until we find a solution with cost <= w * optimal, or time out."""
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
        self._error_sums = [0.0, 0.0]  # running sums of the errors of h and d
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
                return finish()  # some goal is unreachable
            root_paths.append(low.path)
            root_lbs.append(low.lower_bound)
        root = EECBSNode(
            None, None, root_paths, root_lbs, find_all_conflicts(root_paths), 0
        )
        stats.ct_generated = 1
        self._evaluate(root, floor=0)

        # 3 heaps over the same nodes. An entry is skipped if the node is closed
        # or its version changed (lazy delete).
        cleanup: list = []  # by lb
        open_list: list = []  # by f_hat
        focal: list = []  # by d_hat, only nodes with f_hat <= w * LB
        outside_focal: list = []  # f_hat > w * LB, wait here until LB grows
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
                break  # nothing left, no solution
            if best_lb.lb > lower_bound:
                # LB never goes down, a child's lb is at least its parent's
                lower_bound = best_lb.lb
                bound = w * lower_bound + BOUND_EPS
                while outside_focal and outside_focal[0][0] <= bound:
                    entry = heappop(outside_focal)
                    if live(entry):
                        node = entry[-1]
                        heappush(focal, (node.d_hat, *entry))

            # EES rule: FOCAL head, else OPEN head, else CLEANUP head.
            # the CLEANUP head always has cost <= w * LB, so the bound holds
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
                insert(node)  # put it back with the new version
                return
            children.append(child)

        for child in children:
            self._evaluate(child, floor=node.lb)
            insert(child)
        if children:
            # learn the one-step error of h and d from the best child
            best = min(children, key=lambda c: c.cost + c.h)
            self._error_sums[0] += (best.cost + best.h) - (node.cost + node.h)
            self._error_sums[1] += len(best.conflicts) - (len(node.conflicts) - 1)
            self._error_count += 1

    def _make_child(
        self, node: EECBSNode, constraint: AgentConstraint
    ) -> EECBSNode | None:
        """Same as in ECBS, plus copying the caches."""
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
        # a new constraint can't make the optimum smaller, so keep the larger bound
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
        """Bypass: take the child's path into node instead of splitting.

        The new path is not longer and has fewer conflicts.
        """
        node.paths[agent] = child.paths[agent]
        node.cost = child.cost
        node.conflicts = child.conflicts
        node.mdds.pop(agent, None)  # path cost may have changed
        node.version += 1
        node.closed = False
        self._evaluate(node, floor=node.lb)

    @staticmethod
    def _conflicts_after_replan(old_conflicts, paths, agent) -> list[Conflict]:
        conflicts = [c for c in old_conflicts if agent not in (c.agent_a, c.agent_b)]
        for other in range(len(paths)):
            if other != agent:
                a, b = min(agent, other), max(agent, other)
                conflicts.extend(find_conflicts_between(a, paths[a], b, paths[b]))
        return conflicts

    def _evaluate(self, node: EECBSNode, floor: int) -> None:
        """Set h, lb, d_hat and f_hat.

        d_hat = d / (1 - mean_d), f_hat = cost + h + mean_h * d_hat.
        Not updated later when the error averages change.
        """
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

    def _choose_conflict(self, node: EECBSNode) -> Conflict:
        """Cardinal > semi-cardinal > non-cardinal, then earliest (if pc is on)."""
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
                return conflict  # can't do better than the earliest cardinal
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

    def _wdg(self, node: EECBSNode) -> int:
        """h = min vertex cover of the dependency graph (edge weight = delta)."""
        pairs = sorted({(c.agent_a, c.agent_b) for c in node.conflicts})
        edges = {}
        for pair in pairs:
            if pair not in node.deltas:
                node.deltas[pair] = self._pair_delta(node, *pair)
            if node.deltas[pair] > 0:
                edges[pair] = node.deltas[pair]
        return min_weight_vertex_cover(edges)

    def _optimal_cost(self, node: EECBSNode, agent: int) -> int:
        """Optimal cost of agent at this node; also used to raise its LB."""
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
            # never None: the node's own path already satisfies the constraints
            node.optimal_costs[agent] = len(low.path) - 1
        cost = node.optimal_costs[agent]
        node.path_lbs[agent] = max(node.path_lbs[agent], cost)
        return cost

    def _pair_delta(self, node: EECBSNode, i: int, j: int) -> int:
        """delta = (optimal cost of i and j together) - c_i - c_j.

        Solved with a small CBS; 0 if it hits the limit (still a valid h).
        """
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
