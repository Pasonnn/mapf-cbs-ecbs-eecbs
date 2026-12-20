"""Test-only oracle: optimal SOC by brute force, plus random tiny instances."""

import itertools
import random
from heapq import heappop, heappush

from helpers import load_grid

from mapf.grid import UNREACHABLE
from mapf.instance import AgentTask, Instance


def joint_space_optimal_soc(instance: Instance) -> int:
    """Optimal SOC by A* over the joint state space (test-only, tiny instances).

    State = (positions of all agents, set of "finished" agents). A finished agent
    stays at its goal forever and costs nothing more; an unfinished agent pays 1 per
    timestep (waits included, even while standing on its goal). An unfinished agent
    on its goal may become finished at cost 0. An agent's cost is thus the time it
    is marked finished, and the optimum marks it at its last arrival, so the optimal
    total equals the optimal SOC with "cost = last arrival at the goal".
    Moves: all unfinished agents simultaneously wait or step to a neighbor; a joint
    move is rejected on a vertex conflict (same cell) or a swap conflict.
    Heuristic: sum of BFS distances of unfinished agents (admissible, consistent).
    Returns -1 if the instance is unsolvable.
    """
    grid, agents = instance.grid, instance.agents
    k = len(agents)
    distances = [grid.bfs_distances_from(agent.goal) for agent in agents]
    all_finished = (1 << k) - 1

    def heuristic(positions, finished) -> int:
        total = 0
        for i in range(k):
            if not finished >> i & 1:
                if distances[i][positions[i]] == UNREACHABLE:
                    return -1
                total += distances[i][positions[i]]
        return total

    best_g: dict = {}
    open_list: list = []
    counter = itertools.count()

    def push(positions, finished, g) -> None:
        h = heuristic(positions, finished)
        state = (positions, finished)
        if h < 0 or best_g.get(state, g + 1) <= g:
            return
        best_g[state] = g
        heappush(open_list, (g + h, -g, next(counter), state))

    push(tuple(agent.start for agent in agents), 0, 0)
    while open_list:
        _, negative_g, _, state = heappop(open_list)
        g = -negative_g
        if best_g[state] != g:
            continue  # stale entry
        positions, finished = state
        if finished == all_finished:
            return g

        for i in range(k):  # mark an agent standing on its goal as finished
            if not finished >> i & 1 and positions[i] == agents[i].goal:
                push(positions, finished | 1 << i, g)

        options = [
            (positions[i],)
            if finished >> i & 1
            else (positions[i], *grid.neighbors(positions[i]))
            for i in range(k)
        ]
        num_active = k - bin(finished).count("1")
        for moved in itertools.product(*options):
            if len(set(moved)) < k:
                continue  # vertex conflict
            if any(
                moved[a] == positions[b] and moved[b] == positions[a]
                for a in range(k)
                for b in range(a + 1, k)
            ):
                continue  # swap conflict (equal cells were already rejected)
            push(moved, finished, g + num_active)
    return -1


def random_instance(map_name: str, k: int, seed: int) -> Instance:
    """Deterministic random instance with distinct starts and distinct goals."""
    grid = load_grid(map_name)
    free = [cell for cell in range(grid.num_cells) if grid.is_passable(cell)]
    rng = random.Random(seed)
    starts, goals = rng.sample(free, k), rng.sample(free, k)
    return Instance(grid, [AgentTask(s, g) for s, g in zip(starts, goals)])
