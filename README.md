# Optimal and Bounded-Suboptimal MAPF: CBS, ECBS, EECBS

Course project for CO5115 Advanced Algorithms, **Topic 9: Optimal & bounded-suboptimal
MAPF**. Given a 4-connected grid and `k` agents, find collision-free paths from every
start to its goal, minimizing the sum of costs (SOC).

| Solver | Guarantee | Module |
|---|---|---|
| CBS with space-time A* | complete, optimal SOC | `src/mapf/cbs.py`, `low_level_astar.py` |
| ECBS (focal search at both levels) | `SOC <= w * optimal` | `src/mapf/ecbs.py`, `low_level_focal.py` |
| EECBS (Explicit Estimation Search), extension | `SOC <= w * optimal` | `src/mapf/eecbs.py` |
| EECBS enhancements: conflict prioritization, bypass, WDG heuristic | same bound | `src/mapf/mdd.py`, `wdg.py` |

All solvers are implemented by the team in pure Python (standard library only).
Every returned solution is re-checked by an independent validator
(`src/mapf/validator.py`) unless Python runs with `-O`.

## Team

| Member (GitHub) | Main ownership |
|---|---|
| JayNguyen168 | Grid/instance model, validator, space-time A*, CBS |
| Pasonnn | Focal search, ECBS, EECBS, MDD, WDG heuristic |
| HuyHoang363 | CLI, benchmark and analysis scripts, reproduction docs |

The full task split (code, report, video) and contribution percentages are in the
report appendix.

## Requirements

- Linux or macOS, Python >= 3.11, [uv](https://docs.astral.sh/uv/) (installs the
  pinned environment from `pyproject.toml` and `uv.lock`).
- `curl` and `unzip` for downloading the benchmark.
- Optional, cross-check only: a C++ compiler, CMake and Boost.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # once
uv sync --extra all                               # pytest, ruff, matplotlib
```

## Quick start

```bash
uv run pytest                 # unit tests for every component (~10 s)
uv run ruff check .

scripts/download_benchmark.sh # MovingAI maps and scenarios into data/ (~1-2 min)

uv run python -m mapf.cli --map data/maps/random-32-32-20.map \
    --scen data/scens/random-32-32-20-random-1.scen --agents 20 \
    --algo ecbs --w 1.1 --timeout 60 --seed 0 --out results/run.csv \
    --paths results/paths.json
```

Each run appends one CSV row: `map, scen, k, algo, w, solved, runtime_s, soc, lb,
subopt, ct_generated, ct_expanded, ll_expanded, peak_mem_kb, seed, makespan,
timeout_s, commit, options`. `--algo` is `cbs`, `ecbs` or `eecbs`; EECBS also takes
`--prioritize-conflicts`, `--bypass` and `--wdg`.

## Reproducing all results

Run from the repository root, on a clean commit (every CSV row records the commit
hash, `-dirty` if there are local changes).

```bash
# 1. Data
scripts/download_benchmark.sh

# 2. Smoke test of the whole pipeline (~1 min)
uv run python scripts/run_benchmark.py --config scripts/configs/smoke.json \
    --out results/smoke.csv

# 3. Full experiment (resumable: re-run the same command after an interruption)
uv run python scripts/run_benchmark.py --config scripts/configs/full.json \
    --out results/benchmark.csv --jobs 4

# 4. Every table and figure of the report
uv run --with pandas --with scipy --extra visual python scripts/analyze.py \
    results/benchmark.csv --out results

# 5. Cross-check against the authors' implementation (optional, needs Boost)
scripts/crosscheck.sh
```

| Step | Output |
|---|---|
| 3 | `results/benchmark.csv`, `results/env.txt` (commit, CPU, RAM, Python, jobs, timeout) |
| 4 | `results/tables/{success,runtime,quality,gap_vs_cbs,wilcoxon}.{csv,tex}` |
| 4 | `results/figures/{success,runtime,runtime_loglog}_<map>.pdf` |
| 5 | `results/crosscheck.csv` |

Experiment settings (`scripts/configs/full.json`): maps empty-32-32, random-32-32-20,
den312d, warehouse-10-20-10-2-1; random scenarios 1-25 per agent count; CBS and ECBS
with `w` in {1.01, 1.05, 1.1, 1.2}; 60 s timeout; seed 0. Each run is a separate
process; runtime and peak memory are measured per run. Expected time: a few hours
with 4 jobs. Hardware, expected runtimes and details: [docs/reproduce.md](docs/reproduce.md).

## Repository layout

```text
src/mapf/      solvers, validator, CLI, visualization
tests/         unit tests (pytest) and small hand-drawn maps in tests/data/
scripts/       download, benchmark runner, analysis, cross-check, configs/
docs/          conventions, reproduction guide, setup, theory notes
data/          downloaded benchmark (git-ignored, see data/README.md)
results/       generated CSVs, tables and figures (git-ignored)
```

## Documentation

- [Solver conventions and usage](docs/solver.md): cost definition, conflicts,
  constraints, CSV format
- [Reproducing the results](docs/reproduce.md)
- [Setup and development](docs/setup.md)
- [MAPF theory notes](docs/mapf-theory.md)

## Third-party code and data

- **Benchmark:** MovingAI MAPF benchmark (Stern et al., 2019), downloaded by
  `scripts/download_benchmark.sh`, not redistributed.
- **Reference implementation:** [Jiaoyang-Li/EECBS](https://github.com/Jiaoyang-Li/EECBS)
  is only built and run as an external binary by `scripts/crosscheck.sh` to compare
  results. No code from it or from any other MAPF repository is included.
- **Libraries:** solvers use only the Python standard library; matplotlib for
  visualization, pandas and scipy for analysis, pytest and ruff for development.

## References

- Sharon et al. (2015), *Conflict-Based Search for Optimal Multi-Agent Pathfinding*, AIJ. [DOI](https://doi.org/10.1016/j.artint.2014.11.006)
- Barer et al. (2014), *Suboptimal Variants of the Conflict-Based Search Algorithm for the Multi-Agent Pathfinding Problem*, SoCS.
- Li, Ruml, Koenig (2021), *EECBS: A Bounded-Suboptimal Search for Multi-Agent Path Finding*, AAAI. [arXiv:2010.01367](https://arxiv.org/abs/2010.01367)
- Stern et al. (2019), *Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks*, SoCS. [arXiv:1906.08291](https://arxiv.org/abs/1906.08291)
- Yu and LaValle (2013), *Structure and Intractability of Optimal Multi-Robot Path Planning on Graphs*, AAAI.
- [MovingAI MAPF benchmarks](https://movingai.com/benchmarks/mapf)
