# Optimal and Bounded-Suboptimal MAPF: CBS, ECBS, EECBS

CO5115 Advanced Algorithms, Topic 9. Find collision-free paths for multiple agents on a 4-connected grid while minimizing their sum of costs (SOC).

| Solver | Role |
| --- | --- |
| **CBS** | Optimal SOC baseline with space-time A*. |
| **ECBS** | Focal-search comparison with a configurable cost bound `w`. |
| **EECBS** | Extension using explicit estimates, with optional conflict prioritization, bypass, and a weighted dependency graph heuristic. |

## Try the demo

[Watch the walkthrough (MP4)](docs/media/mapf-demo.mp4) · [More videos and custom runs](docs/demo.md)

With Python 3.11+ and [uv](https://docs.astral.sh/uv/) installed, run from the repository root:

```bash
scripts/demo.sh
```

The offline example compares all three solvers and shows a timeout when the passing pocket is removed. Use `scripts/demo.sh --help` to choose a map, agent scenario, solver, or video output. Runs write replays and metrics under `results/demo.*/`.

## Reproduce all results

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/). From the repository root:

```bash
# Environment and tests
uv sync --locked --extra all
MPLBACKEND=Agg uv run --locked --extra all --with pandas --with scipy \
    python -m pytest -q -rs -W error

# MovingAI maps and scenarios (~1-2 min)
scripts/download_benchmark.sh

# Experiments (resumable: repeat a command after an interruption)
uv run --locked python scripts/run_benchmark.py --config scripts/configs/full.json \
    --out results/full/benchmark.csv --jobs 4          # ~4.3 h on 4 cores
uv run --locked python scripts/run_benchmark.py --config scripts/configs/ablation.json \
    --out results/ablation/ablation.csv --jobs 4       # ~3.3 h on 4 cores
uv run --locked python -O scripts/profile_solver.py \
    --config scripts/configs/profile.json --out results/profile

# Tables and figures of the report
MPLBACKEND=Agg uv run --locked --with pandas --with scipy --extra visual \
    python scripts/analyze.py results/full/benchmark.csv --out results/full
MPLBACKEND=Agg uv run --locked --with pandas --with scipy --extra visual \
    python scripts/analyze.py results/ablation/ablation.csv --out results/ablation
```

The experiment settings are in `scripts/configs/`. Outputs, run times and the optional
cross-check with the reference EECBS implementation are described in
[docs/reproduce.md](docs/reproduce.md).

## Documentation

- [Setup and development](docs/setup.md) · [Test coverage and verification](docs/verification.md)
- [Solver conventions, CLI, and output fields](docs/solver.md) · [MAPF theory](docs/mapf-theory.md)
- [MovingAI benchmarks, analysis, and optional reference cross-check](docs/reproduce.md)
- [Course materials](docs/course-materials/README.md)

## Team

| Member | Main ownership |
| --- | --- |
| [JayNguyen168](https://github.com/JayNguyen168) | Grid and instance model, validator, space-time A*, CBS |
| [Pasonnn](https://github.com/Pasonnn) | Focal search, ECBS, EECBS, MDD, WDG heuristic |
| [HuyHoang363](https://github.com/HuyHoang363) | CLI, benchmark and analysis scripts, reproduction docs |

Key references: [CBS](https://doi.org/10.1016/j.artint.2014.11.006), [EECBS](https://arxiv.org/abs/2010.01367), and [MovingAI MAPF benchmarks](https://movingai.com/benchmarks/mapf).
