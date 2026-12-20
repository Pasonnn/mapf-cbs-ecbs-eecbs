"""CBS tests: hand-computed instances plus a brute-force joint-space A* oracle."""

import pytest
from brute_force import joint_space_optimal_soc, random_instance
from helpers import make_instance

from mapf.cbs import CBSSolver
from mapf.instance import Instance
from mapf.validator import validate_solution

TEST_TIMEOUT = 30.0


def solve_and_validate(instance: Instance):
    result = CBSSolver(instance).solve(TEST_TIMEOUT)
    assert result.stats.solved
    check = validate_solution(instance, result.paths)
    assert check.valid, check.error
    assert check.sum_of_costs == result.stats.soc
    assert check.makespan == result.stats.makespan
    assert result.stats.lb == result.stats.soc
    return result


# --- Hand-computed instances -------------------------------------------------------


def test_swap_in_corridor_with_niche() -> None:
    # corridor_niche_5x2.map:   x: 0 1 2 3 4
    #   y=0  .....
    #   y=1  @.@@@              (the only niche is (1,1))
    # A: (0,0)->(4,0), B: (4,0)->(0,0). Each needs 4 steps alone, but they cannot pass
    # each other in the corridor, so one agent must step into the niche.
    # - A uses the niche: A reaches (1,1) at t=2 at the earliest. B goes straight:
    #   (3,0)t1, (2,0)t2, (1,0)t3, (0,0)t4, cost 4. B is on (1,0) at t=3, so A waits
    #   in the niche, re-enters (1,0) at t=4, then (2,0)t5, (3,0)t6, (4,0)t7: cost 7.
    #   A cannot leave earlier because B leaves (1,0) at t=4 at the earliest.
    #   SOC = 4 + 7 = 11.
    # - B uses the niche: B reaches (1,1) at t=4 at the earliest; A cost 7, B cost 6,
    #   SOC = 13.
    # Optimal SOC = 11.
    instance = make_instance(
        "corridor_niche_5x2.map", [((0, 0), (4, 0)), ((4, 0), (0, 0))]
    )
    assert solve_and_validate(instance).stats.soc == 11
    assert joint_space_optimal_soc(instance) == 11


def test_crossing_at_center() -> None:
    # open_3x3: A (0,1)->(2,1), B (1,0)->(1,2). Each agent's only length-2 path goes
    # through the center (1,1) at t=1, so both cannot cost 2. One agent waiting once
    # (cost 3) suffices. Optimal SOC = 2 + 3 = 5.
    instance = make_instance("open_3x3.map", [((0, 1), (2, 1)), ((1, 0), (1, 2))])
    result = solve_and_validate(instance)
    assert result.stats.soc == 5
    assert result.stats.ct_expanded >= 2  # the root has a conflict


def test_agent_parked_at_goal_blocks_passage() -> None:
    # open_3x3: A already sits on its goal, the center (1,1). B: (0,1)->(2,1).
    # Option 1: B detours through the top/bottom row: B 4, A 0, SOC 4.
    # Option 2: A steps to (1,0) at t=1 and returns at t=2 (cost 2), B goes straight
    #   (cost 2): SOC 4.
    # Below 4 is impossible: either A leaves its goal (cost >= 2, it must return) or
    # B avoids the center (shortest detour 4). Optimal SOC = 4.
    # Requires detecting conflicts with an agent parked at its goal.
    instance = make_instance("open_3x3.map", [((1, 1), (1, 1)), ((0, 1), (2, 1))])
    assert solve_and_validate(instance).stats.soc == 4


def test_swap_in_2x2() -> None:
    # open_2x2: A (0,0)->(1,0), B (1,0)->(0,0). Swapping directly is a swap conflict.
    # If one agent moves straight (cost 1), the other must go around the bottom row
    # (3 steps). If neither moves straight at t=0, each costs >= 2 and one must still
    # go around (>= 3), so >= 5. Optimal SOC = 1 + 3 = 4.
    instance = make_instance("open_2x2.map", [((0, 0), (1, 0)), ((1, 0), (0, 0))])
    assert solve_and_validate(instance).stats.soc == 4


def test_following_and_rotation_are_allowed() -> None:
    # open_2x2 with four agents rotating clockwise: each enters the cell the agent
    # ahead leaves at the same time. Only vertex and swap conflicts exist in this
    # model (no following or cycle conflicts), so everyone moving at t=0 is valid:
    # SOC = 4 * 1 = 4.
    instance = make_instance(
        "open_2x2.map",
        [((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (0, 1)), ((0, 1), (0, 0))],
    )
    result = solve_and_validate(instance)
    assert result.stats.soc == 4
    assert result.stats.ct_expanded == 1


def test_independent_agents_need_no_branching() -> None:
    instance = make_instance("empty_8x8.map", [((0, 0), (7, 0)), ((0, 7), (7, 7))])
    result = solve_and_validate(instance)
    assert result.stats.soc == 14
    assert result.stats.ct_generated == result.stats.ct_expanded == 1


def test_unreachable_goal_is_unsolved() -> None:
    instance = make_instance("two_rooms_5x3.map", [((0, 0), (4, 0))])
    result = CBSSolver(instance).solve(TEST_TIMEOUT)
    assert not result.stats.solved
    assert not result.stats.timed_out
    assert result.paths == []


def test_unsolvable_swap_in_corridor_times_out() -> None:
    # A 5x1 corridor with no niche: unsolvable and the CT is infinite, so CBS must
    # stop because of the timeout.
    instance = make_instance("corridor_5x1.map", [((0, 0), (4, 0)), ((4, 0), (0, 0))])
    result = CBSSolver(instance).solve(0.5)
    assert not result.stats.solved
    assert result.stats.timed_out
    assert 0.5 <= result.stats.runtime_s < 5.0
    assert result.stats.soc == -1


# --- Cross-check against the brute-force oracle ------------------------------------

BRUTE_FORCE_CASES = [
    # (map, k, number of seeds, minimum instances that must need branching)
    ("empty_8x8.map", 2, 30, 2),
    ("empty_8x8.map", 3, 20, 3),
    ("open_3x3.map", 2, 20, 3),
    ("open_3x3.map", 3, 20, 6),
    ("open_3x3.map", 4, 10, 5),
    ("tiny_6x4.map", 2, 20, 2),
    ("tiny_6x4.map", 3, 20, 4),
    ("tiny_6x4.map", 4, 8, 3),
    ("corridor_niche_5x2.map", 2, 20, 5),
]


@pytest.mark.parametrize(
    ("map_name", "k", "num_seeds", "min_branching"), BRUTE_FORCE_CASES
)
def test_cbs_matches_brute_force(map_name, k, num_seeds, min_branching) -> None:
    solvable = needed_branching = 0
    for seed in range(num_seeds):
        instance = random_instance(map_name, k, seed)
        optimal = joint_space_optimal_soc(instance)
        if optimal < 0:
            continue  # unsolvable: CBS would not terminate, skip
        solvable += 1
        result = solve_and_validate(instance)
        assert result.stats.soc == optimal, f"{map_name} k={k} seed={seed}"
        needed_branching += result.stats.ct_expanded > 1
    assert solvable > 0
    # Guard against a vacuous pass on instances without any conflicts.
    assert needed_branching >= min_branching
