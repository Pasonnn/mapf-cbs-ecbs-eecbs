# Reproducing the Results

Run these commands from the repository root. For the quick no-download example,
see [Demo](demo.md). For solver conventions, see [Solver usage](solver.md).

## 1. Environment

Follow [Setup](setup.md) and run the [verification commands](verification.md).
The analysis command below installs pandas and scipy on demand; they are not
solver dependencies.

## 2. Benchmark data

```bash
scripts/download_benchmark.sh   # ~8 MB of archives, ~1-2 min
```

This fetches the [MovingAI MAPF benchmark](https://movingai.com/benchmarks/mapf)
archives into `data/downloads/` and extracts the four configured maps
(`empty-32-32`, `random-32-32-20`, `den312d`, `warehouse-10-20-10-2-1`) with 25
random scenarios each into `data/maps/` and `data/scens/`. Downloaded files are not
redistributed by this repository.

## 3. Experiments

Commit first: every CSV row records the commit hash (`-dirty` if the working tree
has changes) and the reproducibility rules in `AGENTS.md` require it.

```bash
# Quick check that everything is wired up:
uv run --locked python scripts/run_benchmark.py --config scripts/configs/smoke.json \
    --out results/smoke/smoke.csv

# Full experiment (resumable; re-run the same command after an interruption):
uv run --locked python scripts/run_benchmark.py --config scripts/configs/full.json \
    --out results/full/benchmark.csv --jobs 4
```

`scripts/configs/full.json` defines the experiment: 4 maps x 25 scenarios, CBS
and ECBS with `w` in {1.01, 1.05, 1.1, 1.2}, a 60 s timeout per run, and the agent
counts per map. Each (map, solver) stops at the first agent count where no
scenario is solved. Later levels are **not run**, not zero-success results.
Allow several hours for the full sweep. `env.txt` next to the CSV records the
machine, Python version, commit, timeout and number of parallel jobs. Runs execute
in separate processes so the runner can record their peak memory. Processes that
overrun the timeout grace period are killed and recorded as unsolved. See the
[verified full run](verification.md#full-movingai-benchmark) for audited counts
and the local artifact directory.

Worker errors, such as an unreadable scenario, stop the sweep with a nonzero
exit instead of counting as unsolved. Completed rows are retained. Fix the
error and repeat the same command to run the remaining cases. If an older
runner already wrote rows for worker errors, start with a new output path.

## 4. Tables and figures

```bash
MPLBACKEND=Agg uv run --locked --with pandas --with scipy --extra visual \
    python scripts/analyze.py results/full/benchmark.csv --out results/full
```

For the smoke run, substitute `results/smoke/smoke.csv` and `results/smoke`.
Analysis uses the timeout for unsolved runs in runtime comparisons, and omits the
median when fewer than half of the runs solve. Paths below are relative to the
selected output directory.

| Output | Content |
|---|---|
| `tables/success.{csv,tex}`, `figures/success_<map>.pdf` | Success rate by agent count |
| `tables/runtime.{csv,tex}`, `figures/runtime_<map>.pdf`, `figures/runtime_loglog_<map>.pdf` | Median runtime and IQR (unsolved = timeout) |
| `tables/quality.{csv,tex}` | SOC and `soc / lb` per solver and agent count |
| `tables/gap_vs_cbs.{csv,tex}` | ECBS SOC relative to optimal CBS on instances both solve |
| `tables/wilcoxon.{csv,tex}` | Wilcoxon signed-rank tests on paired runtimes |

## 5. Cross-check with the reference implementation

```bash
scripts/crosscheck.sh   # needs Boost: see the header of the script
```

It builds [Jiaoyang-Li/EECBS](https://github.com/Jiaoyang-Li/EECBS) at a pinned
commit inside the git-ignored `third_party_check/` and solves 20 instances with
both implementations (`results/crosscheck.csv`). With `w = 1` both are optimal, so
the sums of costs must be identical; with `w = 1.1` it compares the number of
solved instances and checks the bound. The reference code is only executed for
comparison and is not part of this project.

## Compare runs fairly

Runtimes depend on the machine and on `--jobs`. Keep each run's `env.txt` with
its CSV, and resume only with the same commit, configuration, and settings.
For background, see Sharon et al. (2015) on [CBS](https://doi.org/10.1016/j.artint.2014.11.006),
Barer et al. (2014) on ECBS, Li et al. (2021) on [EECBS](https://arxiv.org/abs/2010.01367), and the
[MAPF benchmark paper](https://arxiv.org/abs/1906.08291).
