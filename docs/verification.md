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
of being skipped. The walkthrough shows the original 236-test run.

## What the tests establish

| Area | Evidence and expected behavior |
| --- | --- |
| Model and path validity | [`test_grid.py`](../tests/test_grid.py), [`test_instance.py`](../tests/test_instance.py), [`test_conflict.py`](../tests/test_conflict.py) and [`test_validator.py`](../tests/test_validator.py) cover parsing, illegal moves, vertex and edge-swap conflicts, persistent goals, and cost accounting. |
| CBS optimum | [`test_cbs.py`](../tests/test_cbs.py) checks hand-computed optima, including a crossing (SOC 5) and a passing pocket (SOC 11). It also compares CBS with a separate [joint-state oracle](../tests/brute_force.py) on seeded instances with 2–4 agents, and requires cases that actually branch. |
| ECBS and EECBS | [`test_ecbs.py`](../tests/test_ecbs.py) and [`test_eecbs.py`](../tests/test_eecbs.py) check hand-computed cases and compare seeded cases with CBS at `w = 1.01, 1.05, 1.1, 1.2`. They check valid paths, costs, and `lower bound <= CBS optimum <= returned SOC <= w × lower bound`; EECBS exercises all eight enhancement combinations. The hand-computed cases provide an independent reference as well. [`test_low_level_focal.py`](../tests/test_low_level_focal.py) also checks bounded search against space-time A* under constraints. |
| Failure cases | Solver tests distinguish an unreachable goal from a search cutoff. [`test_cli.py`](../tests/test_cli.py) checks that unsuccessful searches log no costs, invalid requests write no row, and valid paths export with the documented coordinates. |
| Reproduction | [`test_benchmark_scripts.py`](../tests/test_benchmark_scripts.py) checks early stopping, resume without duplicate rows, memory capture, and the actual success rates and cost gap on a fixture with both solved and unsolved runs. [`test_visualization.py`](../tests/test_visualization.py) checks full grid dimensions, plotted positions after an agent parks at its goal, GIF frame count and playback interval, older exports, invalid inputs, and the missing-FFmpeg error. |

The passing-pocket test checks that relaxing ECBS from `w=1` to `w=1.2`
reduces expansions without violating the bound. The three-agent replay fixture
checks that EECBS branches, has SOC 9 against the joint-state oracle, and
finishes at tick 4.

These are finite checks, not a proof of optimality or the `w` bound. Random
bound comparisons use cases with a usable optimal reference and require a
minimum count to avoid passing on an empty sample. Runtime on the small fixtures
is not a performance claim about the full benchmark.

## Evidence from real inputs

The [recorded demo](demo.md) includes the offline fixture and the MovingAI smoke
configuration (`random-32-32-20`, scenarios 1–3, 5/10/15 agents, seed 0, 10 s
budget, ECBS `w=1.1`). The smoke run solves 18/18 cases and exercises CSV, paired
cost comparison, and plot generation.

### Full MovingAI benchmark

The report uses the full sweep completed on 2026-12-21 at
[`896dd51`](https://github.com/Pasonnn/mapf-cbs-ecbs-eecbs/commit/896dd51bd9233cd595b58218febdeba2a9e316d8)
in about 4 hours 20 minutes, using CPython 3.15.2 on Linux with an Intel Core
i5-10300H (4 cores, 8 threads, 16 GB) and four workers. It used
[`full.json`](../scripts/configs/full.json): random scenarios 1–25, seed 0, CBS
and ECBS at `w = 1.01, 1.05, 1.1, 1.2`, and a 60 s cutoff per run. Agent counts
increased by 10 as shown below. The EECBS ablation and the profiling in the report
ran on the same machine (see [Reproduction](reproduce.md#3-experiments)).

| Map | Configured agent counts | Runs recorded | Solved |
| --- | ---: | ---: | ---: |
| `empty-32-32` | 10–150 | 1,675 | 1,420 |
| `random-32-32-20` | 10–120 | 1,125 | 821 |
| `den312d` | 10–120 | 1,225 | 1,018 |
| `warehouse-10-20-10-2-1` | 10–120 | 1,350 | 1,205 |
| **Total** | | **5,375** | **4,464** |

- Each of the 215 recorded map/solver/agent-count batches contains exactly 25
  distinct scenarios. Eight map-and-solver combinations stopped at a zero-success
  level, so 1,000 of the 6,375 configured runs were not started. Do not count
  them as timeouts.
- All 911 unsolved runs reached the cutoff and left cost fields blank. One solved
  run finished 0.23 s past the cutoff (`den312d` scenario 12, 110 agents, ECBS
  `w = 1.05`, 60.23 s): the solvers check the clock between constraint-tree
  expansions, so the last expansion can overrun slightly. All 1,032 matched cases
  where both CBS and ECBS solved satisfied
  `lower bound <= CBS SOC <= ECBS SOC <= w × CBS SOC`.
- `scripts/analyze.py` at the current `main` produced all tables and figures from
  this CSV, including constraint-tree size, low-level expansions, peak memory and
  runtime growth fits.

The artifacts from this run are local in `results/full/`; they are not committed.
Follow the [reproduction commands](reproduce.md#3-experiments) to regenerate
them. EECBS and the optional C++ reference check were not part of this sweep.

### Independent reproduction

The same configuration and commit were also run on a second machine (AMD Ryzen
AI 7 H 350, CPython 3.13.5, four workers, about 4 hours 20 minutes; artifacts in
that machine's `results/full-896dd51/`). Its audit found 214 complete batches of
25 scenarios, every unsolved run at the cutoff with blank costs, every solved run
within budget, and all of its 1,032 matched CBS/ECBS cases within the bound.
Resuming left its CSV byte-for-byte unchanged.

| Map | Runs (this run / reproduction) | Solved (this run / reproduction) |
| --- | ---: | ---: |
| `empty-32-32` | 1,675 / 1,675 | 1,420 / 1,418 |
| `random-32-32-20` | 1,125 / 1,100 | 821 / 819 |
| `den312d` | 1,225 / 1,225 | 1,018 / 1,017 |
| `warehouse-10-20-10-2-1` | 1,350 / 1,350 | 1,205 / 1,205 |
| **Total** | **5,375 / 5,350** | **4,464 / 4,459** |

The runs differ only near the cutoff: a few instances solve just under 60 s on
one machine and time out on the other. On `random-32-32-20` this moved one
zero-success level, so the reproduction stopped one batch (25 runs) earlier.
