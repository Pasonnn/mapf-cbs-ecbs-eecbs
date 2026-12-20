import itertools
import random

from helpers import make_instance

from mapf.cbs import CBSSolver
from mapf.eecbs import EECBSNode, EECBSOptions, EECBSSolver
from mapf.wdg import EXACT_COMPONENT_LIMIT, min_weight_vertex_cover


def brute_force_cover(edges: dict[tuple[int, int], int]) -> int:
    vertices = sorted({v for edge in edges for v in edge})
    top = max(edges.values(), default=0)
    best = None
    for values in itertools.product(range(top + 1), repeat=len(vertices)):
        x = dict(zip(vertices, values))
        if all(x[i] + x[j] >= w for (i, j), w in edges.items()):
            total = sum(values)
            best = total if best is None else min(best, total)
    return best or 0


def test_cover_small_cases() -> None:
    assert min_weight_vertex_cover({}) == 0
    assert min_weight_vertex_cover({(0, 1): 3}) == 3
    assert min_weight_vertex_cover({(0, 1): 1, (1, 2): 1}) == 1  # pick the middle
    assert min_weight_vertex_cover({(0, 1): 1, (1, 2): 1, (0, 2): 1}) == 2  # triangle
    assert min_weight_vertex_cover({(0, 1): 2, (2, 3): 1}) == 3  # two components


def test_cover_matches_brute_force_on_random_graphs() -> None:
    rng = random.Random(7)
    for _ in range(150):
        n = rng.randint(2, 6)
        edges = {
            (i, j): rng.randint(1, 3)
            for i, j in itertools.combinations(range(n), 2)
            if rng.random() < 0.5
        }
        assert min_weight_vertex_cover(edges) == brute_force_cover(edges), edges


def test_large_component_uses_admissible_matching_bound() -> None:
    n = EXACT_COMPONENT_LIMIT + 2
    path = {(i, i + 1): 1 for i in range(n - 1)}  # a path: exact cover = n // 2
    assert min_weight_vertex_cover(path) <= n // 2


def test_crossing_pair_has_delta_one() -> None:
    # open_3x3 crossing at the center: c_i = c_j = 2 and the joint optimum is 5.
    instance = make_instance("open_3x3.map", [((0, 1), (2, 1)), ((1, 0), (1, 2))])
    solver = EECBSSolver(instance, 1.0, EECBSOptions(wdg=True))
    solver.solve(5.0)  # initializes planners and stats
    root = EECBSNode(None, None, [], [0, 0], [], 0)
    assert solver._pair_delta(root, 0, 1) == 1
    assert root.path_lbs == [2, 2]  # tightened to the optimal individual costs


def test_wdg_lower_bound_never_exceeds_optimum() -> None:
    # The root CLEANUP key with WDG must stay <= the optimal SOC (from CBS).
    for pairs in (
        [((0, 1), (2, 1)), ((1, 0), (1, 2))],
        [((1, 1), (1, 1)), ((0, 1), (2, 1))],
        [((0, 0), (2, 2)), ((2, 2), (0, 0)), ((2, 0), (0, 2))],
    ):
        instance = make_instance("open_3x3.map", pairs)
        optimum = CBSSolver(instance).solve(10.0).stats.soc
        stats = EECBSSolver(instance, 1.0, EECBSOptions(wdg=True)).solve(10.0).stats
        assert stats.lb <= optimum == stats.soc
