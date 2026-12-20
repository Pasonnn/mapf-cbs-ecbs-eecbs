# Optimal and Bounded-Suboptimal MAPF: CBS, ECBS, EECBS

CO5115 Advanced Algorithms, Topic 9. Find collision-free paths for multiple agents on a 4-connected grid while minimizing their sum of costs (SOC).

| Solver | Role |
| --- | --- |
| **CBS** | Optimal SOC baseline with space-time A*. |
| **ECBS** | Focal-search comparison with a configurable cost bound `w`. |
| **EECBS** | Extension using explicit estimates, with optional conflict prioritization, bypass, and a weighted dependency graph heuristic. |

## Try the demo

[Watch the walkthrough (MP4)](docs/media/mapf-demo.mp4) · [Read the transcript and demo guide](docs/demo.md)

With Python 3.11+ and [uv](https://docs.astral.sh/uv/) installed, run from the repository root:

```bash
scripts/demo.sh
```

The local example runs all three solvers, compares their costs, and writes path animations, JSON and CSV to `results/demo.*/`. It also shows a timeout on the same corridor without a passing pocket.

## Documentation

- [Setup and development](docs/setup.md) · [Test coverage and verification](docs/verification.md)
- [Solver conventions, CLI, and output fields](docs/solver.md) · [MAPF theory](docs/mapf-theory.md)
- [MovingAI benchmarks, analysis, and optional reference cross-check](docs/reproduce.md)
- [Course materials](docs/course-materials/README.md) · [Draft report and build instructions](report/README.md)

## Team

| Member | Main ownership |
| --- | --- |
| [JayNguyen168](https://github.com/JayNguyen168) | Grid and instance model, validator, space-time A*, CBS |
| [Pasonnn](https://github.com/Pasonnn) | Focal search, ECBS, EECBS, MDD, WDG heuristic |
| [HuyHoang363](https://github.com/HuyHoang363) | CLI, benchmark and analysis scripts, reproduction docs |

Key references: [CBS](https://doi.org/10.1016/j.artint.2014.11.006), [EECBS](https://arxiv.org/abs/2010.01367), and [MovingAI MAPF benchmarks](https://movingai.com/benchmarks/mapf).
