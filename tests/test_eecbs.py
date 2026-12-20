"""EECBS tests: same guarantees as ECBS for every combination of enhancements."""

import itertools

import pytest
from brute_force import joint_space_optimal_soc, random_instance
from helpers import data_path, make_instance
from test_ecbs import HAND_INSTANCES, RANDOM_FAMILIES

from mapf.cbs import CBSSolver
from mapf.eecbs import EECBSOptions, EECBSSolver
from mapf.instance import Instance, load_instance
from mapf.validator import validate_solution

TEST_TIMEOUT = 30.0
EPS = 1e-9
ALL_OPTIONS = [
    EECBSOptions(pc, bypass, wdg)
    for pc, bypass, wdg in itertools.product((False, True), repeat=3)
]


def option_id(options: EECBSOptions) -> str:
    return options.label or "plain"


def solve_eecbs(instance: Instance, w: float, options: EECBSOptions):
    result = EECBSSolver(instance, w, options).solve(TEST_TIMEOUT)
    stats = result.stats
    assert stats.solved
    check = validate_solution(instance, result.paths)
    assert check.valid, check.error
    assert check.sum_of_costs == stats.soc
    assert check.makespan == stats.makespan
    assert 0 <= stats.lb <= stats.soc <= w * stats.lb + EPS
    return result


def instances_with_optimum():
    """Random instances of the CBS/ECBS test families, with CBS's optimal SOC."""
    for map_name, k, num_seeds in RANDOM_FAMILIES:
        for seed in range(min(num_seeds, 10)):
            instance = random_instance(map_name, k, seed)
            optimum = CBSSolver(instance).solve(TEST_TIMEOUT).stats
            if optimum.solved:
                yield f"{map_name} k={k} seed={seed}", instance, optimum.soc


CASES = list(instances_with_optimum())


@pytest.mark.parametrize("options", ALL_OPTIONS, ids=option_id)
@pytest.mark.parametrize("name", HAND_INSTANCES)
def test_w1_is_optimal_on_hand_instances(name: str, options: EECBSOptions) -> None:
    map_name, pairs, optimum = HAND_INSTANCES[name]
    stats = solve_eecbs(make_instance(map_name, pairs), 1.0, options).stats
    assert stats.soc == stats.lb == optimum


@pytest.mark.parametrize("options", ALL_OPTIONS, ids=option_id)
def test_w1_matches_cbs_on_random_instances(options: EECBSOptions) -> None:
    for label, instance, optimum in CASES:
        assert solve_eecbs(instance, 1.0, options).stats.soc == optimum, label


@pytest.mark.parametrize("options", ALL_OPTIONS, ids=option_id)
@pytest.mark.parametrize("w", [1.01, 1.05, 1.1, 1.2])
def test_bound_on_random_instances(w: float, options: EECBSOptions) -> None:
    assert len(CASES) >= 50
    for label, instance, optimum in CASES:
        stats = solve_eecbs(instance, w, options).stats
        assert stats.lb <= optimum <= stats.soc <= w * optimum + EPS, label


def test_three_agent_demo_matches_joint_space_oracle() -> None:
    instance = load_instance(data_path("open_3x3.map"), data_path("open_3x3.scen"), 3)
    optimum = joint_space_optimal_soc(instance)
    result = solve_eecbs(instance, 1.2, EECBSOptions(True, True, True))
    stats = result.stats
    assert stats.soc == optimum == 9
    assert stats.makespan == 4
    assert stats.ct_expanded > 1  # The fixture exercises conflict resolution.


def test_bypass_is_used() -> None:
    # Over the random families, bypass must trigger at least once, otherwise the
    # tests above would not exercise it.
    total = sum(
        EECBSSolver(instance, 1.2, EECBSOptions(bypass=True))
        .solve(TEST_TIMEOUT)
        .stats.bypasses
        for _, instance, _ in CASES
    )
    assert total > 0


def test_unreachable_goal_and_timeout() -> None:
    blocked = make_instance("two_rooms_5x3.map", [((0, 0), (4, 0))])
    stats = EECBSSolver(blocked, 1.1).solve(TEST_TIMEOUT).stats
    assert not stats.solved and not stats.timed_out

    swap = make_instance("corridor_5x1.map", [((0, 0), (4, 0)), ((4, 0), (0, 0))])
    options = EECBSOptions(True, True, True)
    stats = EECBSSolver(swap, 1.1, options).solve(0.5).stats
    assert not stats.solved and stats.timed_out


def test_rejects_w_below_one() -> None:
    with pytest.raises(ValueError):
        EECBSSolver(make_instance("open_3x3.map", [((0, 0), (2, 2))]), 0.5)
