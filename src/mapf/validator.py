"""Checks a MAPF solution.

Written with simple loops on purpose and doesn't use any solver code, so a bug in
the solver can't also hide here.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from mapf.instance import Instance


@dataclass
class ValidationResult:
    valid: bool
    error: str = ""
    sum_of_costs: int = -1  # -1 if invalid
    makespan: int = -1


def agent_cost(path: Sequence[int], goal: int) -> int:
    """Time of the last arrival at goal (waiting at the goal at the end is free)."""
    for t in range(len(path) - 1, -1, -1):
        if path[t] != goal:
            return t + 1
    return 0


def validate_solution(
    instance: Instance, paths: Sequence[Sequence[int]]
) -> ValidationResult:
    """Check paths: start/goal, free cells, legal moves, no vertex/swap conflict.

    Agents that finished are treated as standing on their goal.
    """
    grid = instance.grid
    if len(paths) != instance.num_agents:
        return ValidationResult(
            False, f"{len(paths)} paths for {instance.num_agents} agents"
        )

    def describe(cell: int) -> str:
        if not grid.is_valid_cell(cell):
            return f"cell#{cell}"
        return f"(x={grid.x_of(cell)},y={grid.y_of(cell)})"

    # each path by itself
    costs = []
    for agent, (task, path) in enumerate(zip(instance.agents, paths)):
        if not path:
            return ValidationResult(False, f"agent {agent}: empty path")
        if path[0] != task.start:
            return ValidationResult(False, f"agent {agent}: does not start at start")
        if path[-1] != task.goal:
            return ValidationResult(False, f"agent {agent}: does not end at goal")
        for t, cell in enumerate(path):
            if not grid.is_passable(cell):
                return ValidationResult(
                    False, f"agent {agent}: blocked cell {describe(cell)} at t={t}"
                )
            if t == 0:
                continue
            previous = path[t - 1]
            dx = abs(grid.x_of(cell) - grid.x_of(previous))
            dy = abs(grid.y_of(cell) - grid.y_of(previous))
            if dx + dy > 1:  # 0 = wait, 1 = move
                return ValidationResult(
                    False,
                    f"agent {agent}: invalid move {describe(previous)} -> "
                    f"{describe(cell)} at t={t - 1}",
                )
        costs.append(agent_cost(path, task.goal))

    # then every pair of agents, time step by time step
    def position(agent: int, t: int) -> int:
        path = paths[agent]
        return path[min(t, len(path) - 1)]

    horizon = max(len(path) for path in paths)
    for t in range(horizon):
        for a in range(instance.num_agents):
            for b in range(a + 1, instance.num_agents):
                a_now, b_now = position(a, t), position(b, t)
                if a_now == b_now:
                    return ValidationResult(
                        False,
                        f"vertex conflict between agents {a} and {b} at "
                        f"{describe(a_now)}, t={t}",
                    )
                if t + 1 < horizon:
                    a_next, b_next = position(a, t + 1), position(b, t + 1)
                    if a_now == b_next and b_now == a_next:
                        return ValidationResult(
                            False,
                            f"swap conflict between agents {a} and {b} on "
                            f"{describe(a_now)}-{describe(b_now)}, t={t}->{t + 1}",
                        )

    return ValidationResult(True, "", sum(costs), max(costs, default=0))
