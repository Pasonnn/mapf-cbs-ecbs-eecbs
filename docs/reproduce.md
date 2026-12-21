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
Allow several hours for the full sweep. The runner records the environment and
settings once in `<output>.env.txt` (for example, `benchmark.csv.env.txt`). Runs
execute in separate processes so the runner can record their peak memory.
Processes that overrun the timeout grace period are killed and recorded as
unsolved. See the [verified full run](verification.md#full-movingai-benchmark)
for the historical results and artifact directory.

```bash
# EECBS ablation (resumable as well):
uv run --locked python scripts/run_benchmark.py --config scripts/configs/ablation.json \
    --out results/ablation/ablation.csv --jobs 4
```

`scripts/configs/ablation.json` isolates the EECBS design choices at `w = 1.05`
on `random-32-32-20` and `den312d` (10–120 agents): ECBS, plain EECBS, EECBS with
one enhancement each (conflict prioritization `pc`, `bypass`, `wdg`), and all
three together. With `w = 1.05` ECBS already fails on part of both maps, so the
variants can differ in success rate and not only in runtime. On an Intel i5-10300H
(4 cores, 16 GB) with `--jobs 4` it took about 3.3 h (3,264 runs).

**Tuning and reporting instances are separate.** The EECBS implementation
constants (`WDG_PAIR_MAX_EXPANSIONS`, `WDG_PAIR_TIMEOUT_S`, `MAX_MEAN_D` in
`src/mapf/eecbs.py`, `EXACT_COMPONENT_LIMIT` in `src/mapf/wdg.py`) were chosen
during development on `random-32-32-20` scenario 1 only. The ablation therefore
uses scenarios 2–25 (24 per level). CBS and ECBS have no tuned parameters apart
from `w`, which the full sweep reports for every value, so it uses all 25
scenarios.

```bash
# Profiling (single process, a few minutes; -O skips the validator asserts):
uv run --locked python -O scripts/profile_solver.py \
    --config scripts/configs/profile.json --out results/profile
```

`scripts/configs/profile.json` profiles CBS, ECBS, EECBS and EECBS with WDG on
`random-32-32-20` instances that take a few seconds. Each case writes a cProfile
dump and a text report; `components_own.csv` and `components_inclusive.csv` give
the share of the run spent in each `src/mapf` file, excluding and including the
functions it calls. Profiling roughly doubles runtimes; use the shares, not the
absolute times.

Worker errors, such as an unreadable scenario, stop the sweep with a nonzero
exit instead of counting as unsolved. Completed rows are retained. Fix the
error and repeat the same command to run the remaining cases. If an older
runner already wrote rows for worker errors, start with a new output path.

## 4. Tables and figures

```bash
MPLBACKEND=Agg uv run --locked --with pandas --with scipy --extra visual \
    python scripts/analyze.py results/full/benchmark.csv --out results/full
```

For the smoke run, substitute `results/smoke/smoke.csv` and `results/smoke`; for
the ablation, `results/ablation/ablation.csv` and `results/ablation`.
Analysis uses the timeout for unsolved runs in runtime comparisons, and omits the
median when fewer than half of the runs solve. Paths below are relative to the
selected output directory.

| Output | Content |
|---|---|
| `tables/success.{csv,tex}`, `figures/success_<map>.pdf` | Success rate by agent count |
| `tables/runtime.{csv,tex}`, `figures/runtime_<map>.pdf`, `figures/runtime_loglog_<map>.pdf` | Median runtime and IQR (unsolved = timeout) |
| `tables/quality.{csv,tex}` | SOC and `soc / lb` per solver and agent count |
| `tables/gap_vs_cbs.{csv,tex}` | ECBS SOC relative to optimal CBS on instances both solve |
| `tables/wilcoxon.{csv,tex}` | Wilcoxon signed-rank tests on paired runtimes, including each EECBS variant against plain EECBS |
| `tables/search.{csv,tex}`, `figures/ct_generated_<map>.pdf`, `figures/ll_expanded_<map>.pdf`, `figures/peak_mem_<map>.pdf` | Constraint-tree size and low-level expansions (language-independent effort, solved runs) and peak memory |
| `tables/growth.{csv,tex}` | Fits of median runtime vs. agent count: log-log slope and growth factor per 10 agents, with R² |
| `tables/summary.{csv,tex}` | Per solver: solved instances, and medians over the instances every solver on the map solved |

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

Runtimes depend on the machine and on `--jobs`. Keep each CSV with its
`<output>.env.txt` receipt and leave the map and scenario files unchanged.
Resume with the same commit, configuration, input directory, Python and worker
settings. A mismatch is rejected without changing either file. Historical CSVs
with only `env.txt` still work for analysis; use a new `--out` to run again.
For background, see Sharon et al. (2015) on [CBS](https://doi.org/10.1016/j.artint.2014.11.006),
Barer et al. (2014) on ECBS, Li et al. (2021) on [EECBS](https://arxiv.org/abs/2010.01367), and the
[MAPF benchmark paper](https://arxiv.org/abs/1906.08291).
