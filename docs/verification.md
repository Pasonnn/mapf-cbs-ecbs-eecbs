# Verification

## Run all checks

Run from the repository root. Do not set `PYTHONOPTIMIZE`; solver assertions are
part of these checks.

```bash
MPLBACKEND=Agg uv run --locked --extra all --with pandas --with scipy \
    python -m pytest -q -rs -W error
uv run --locked --extra all ruff check .
```

Include both analysis dependencies so the CSV/PDF integration test runs instead
of being skipped. The recorded run passed all 236 tests with no skips or
warnings. Ruff passed.

## What the tests establish

| Area | Evidence and expected behavior |
| --- | --- |
| Model and path validity | [`test_grid.py`](../tests/test_grid.py), [`test_instance.py`](../tests/test_instance.py), [`test_conflict.py`](../tests/test_conflict.py) and [`test_validator.py`](../tests/test_validator.py) cover parsing, illegal moves, vertex and edge-swap conflicts, persistent goals, and cost accounting. |
| CBS optimum | [`test_cbs.py`](../tests/test_cbs.py) checks hand-computed optima, including a crossing (SOC 5) and a passing pocket (SOC 11). It also compares CBS with a separate [joint-state oracle](../tests/brute_force.py) on seeded instances with 2–4 agents, and requires cases that actually branch. |
| ECBS and EECBS | [`test_ecbs.py`](../tests/test_ecbs.py) and [`test_eecbs.py`](../tests/test_eecbs.py) check hand-computed cases and compare seeded cases with CBS at `w = 1.01, 1.05, 1.1, 1.2`. They check valid paths, costs, and `lower bound <= CBS optimum <= returned SOC <= w × lower bound`; EECBS exercises all eight enhancement combinations. The hand-computed cases provide an independent reference as well. [`test_low_level_focal.py`](../tests/test_low_level_focal.py) also checks bounded search against space-time A* under constraints. |
| Failure cases | Solver tests distinguish an unreachable goal from a search cutoff. [`test_cli.py`](../tests/test_cli.py) checks that unsuccessful searches log no costs, invalid requests write no row, and valid paths export with the documented coordinates. |
| Reproduction | [`test_benchmark_scripts.py`](../tests/test_benchmark_scripts.py) checks early stopping, resume without duplicate rows, memory capture, and the actual success rates and cost gap on a fixture with both solved and unsolved runs. [`test_visualization.py`](../tests/test_visualization.py) solves a fixture and checks that the exported path produces a multi-frame GIF. |

These are finite checks, not a proof of optimality or the `w` bound. Random
bound comparisons use cases with a usable optimal reference and require a
minimum count to avoid passing on an empty sample. Runtime on the small fixtures
is not a performance claim about the full benchmark.

## Evidence from real inputs

The [recorded demo](demo.md) includes the offline fixture and the MovingAI smoke
configuration (`random-32-32-20`, scenarios 1–3, 5/10/15 agents, seed 0, 10 s
budget, ECBS `w=1.1`). The smoke run solves 18/18 cases and exercises CSV, paired
cost comparison, and plot generation. See [Reproduction](reproduce.md) for the
full four-map benchmark and the separate optional C++ reference check.
