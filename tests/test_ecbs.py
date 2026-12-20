"""ECBS tests: w = 1 matches CBS; w > 1 respects soc <= w * opt and lb <= opt."""

import pytest
from brute_force import random_instance
from helpers import make_instance

from mapf.cbs import CBSSolver
from mapf.ecbs import ECBSSolver
from mapf.instance import Instance
from mapf.validator import validate_solution

TEST_TIMEOUT = 30.0
EPS = 1e-9
W_VALUES = [1.01, 1.05, 1.1, 1.2]

# The hand-computed instances of test_cbs.py with their optimal SOC (derivations in
# the comments there).
HAND_INSTANCES = {
    "niche": ("corridor_niche_5x2.map", [((0, 0), (4, 0)), ((4, 0), (0, 0))], 11),
    "crossing": ("open_3x3.map", [((0, 1), (2, 1)), ((1, 0), (1, 2))], 5),
    "parked": ("open_3x3.map", [((1, 1), (1, 1)), ((0, 1), (2, 1))], 4),
    "swap_2x2": ("open_2x2.map", [((0, 0), (1, 0)), ((1, 0), (0, 0))], 4),
    "rotation": (
        "open_2x2.map",
        [((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (0, 1)), ((0, 1), (0, 0))],
        4,
    ),
    "independent": ("empty_8x8.map", [((0, 0), (7, 0)), ((0, 7), (7, 7))], 14),
}

# Same random instance families as the CBS brute-force tests: (map, k, seeds).
RANDOM_FAMILIES = [
    ("empty_8x8.map", 2, 30),
    ("empty_8x8.map", 3, 20),
    ("open_3x3.map", 2, 20),
    ("open_3x3.map", 3, 20),
    ("open_3x3.map", 4, 10),
    ("tiny_6x4.map", 2, 20),
    ("tiny_6x4.map", 3, 20),
    ("tiny_6x4.map", 4, 8),
    ("corridor_niche_5x2.map", 2, 20),
]


def random_instances():
    for map_name, k, num_seeds in RANDOM_FAMILIES:
        for seed in range(num_seeds):
            yield f"{map_name} k={k} seed={seed}", random_instance(map_name, k, seed)


def solve_ecbs(instance: Instance, w: float):
    result = ECBSSolver(instance, w).solve(TEST_TIMEOUT)
    stats = result.stats
    assert stats.solved
    check = validate_solution(instance, result.paths)
    assert check.valid, check.error
    assert check.sum_of_costs == stats.soc
    assert check.makespan == stats.makespan
    assert 0 <= stats.lb <= stats.soc <= w * stats.lb + EPS
    return result


def cbs_optimum(instance: Instance) -> int | None:
    """Optimal SOC from CBS (itself checked against brute force); None if unsolved."""
    result = CBSSolver(instance).solve(TEST_TIMEOUT)
    return result.stats.soc if result.stats.solved else None


@pytest.mark.parametrize("name", HAND_INSTANCES)
def test_w1_matches_optimum_on_hand_instances(name: str) -> None:
    map_name, pairs, optimal = HAND_INSTANCES[name]
    result = solve_ecbs(make_instance(map_name, pairs), 1.0)
    assert result.stats.soc == optimal
    assert result.stats.lb == optimal


def test_w1_matches_cbs_on_random_instances() -> None:
    compared = 0
    for label, instance in random_instances():
        optimal = cbs_optimum(instance)
        if optimal is None:
            continue
        compared += 1
        assert solve_ecbs(instance, 1.0).stats.soc == optimal, label
    assert compared > 100


@pytest.mark.parametrize("w", W_VALUES)
@pytest.mark.parametrize("name", HAND_INSTANCES)
def test_bound_on_hand_instances(name: str, w: float) -> None:
    map_name, pairs, optimal = HAND_INSTANCES[name]
    stats = solve_ecbs(make_instance(map_name, pairs), w).stats
    assert stats.lb <= optimal <= stats.soc <= w * optimal + EPS


@pytest.mark.parametrize("w", W_VALUES)
def test_bound_on_random_instances(w: float) -> None:
    compared = 0
    for label, instance in random_instances():
        optimal = cbs_optimum(instance)
        if optimal is None:
            continue
        stats = solve_ecbs(instance, w).stats
        assert stats.lb <= optimal <= stats.soc <= w * optimal + EPS, label
        compared += 1
    assert compared > 100


def test_relaxing_w_reduces_expansions_on_passing_pocket() -> None:
    instance = make_instance(
        "corridor_niche_5x2.map", [((0, 0), (4, 0)), ((4, 0), (0, 0))]
    )
    exact = solve_ecbs(instance, 1.0).stats
    relaxed = solve_ecbs(instance, 1.2).stats
    assert exact.soc == exact.lb == 11
    assert relaxed.lb <= exact.soc <= relaxed.soc <= 1.2 * relaxed.lb
    assert relaxed.ct_expanded < exact.ct_expanded


def test_unreachable_goal_is_unsolved() -> None:
    instance = make_instance("two_rooms_5x3.map", [((0, 0), (4, 0))])
    result = ECBSSolver(instance, 1.1).solve(TEST_TIMEOUT)
    assert not result.stats.solved
    assert not result.stats.timed_out


def test_unsolvable_swap_in_corridor_times_out() -> None:
    instance = make_instance("corridor_5x1.map", [((0, 0), (4, 0)), ((4, 0), (0, 0))])
    result = ECBSSolver(instance, 1.1).solve(0.5)
    assert not result.stats.solved
    assert result.stats.timed_out
    assert result.stats.soc == result.stats.lb == -1


def test_rejects_w_below_one() -> None:
    with pytest.raises(ValueError):
        ECBSSolver(make_instance("open_3x3.map", [((0, 0), (2, 2))]), 0.99)
