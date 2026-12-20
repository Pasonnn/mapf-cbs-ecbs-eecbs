# Reproducing the Results

Every table and figure in the report comes from the commands below, run from the
repository root. Conventions and solver details are in [solver.md](solver.md).

## 1. Environment

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # once, see setup.md
uv sync --extra all                               # Python >= 3.11, pytest, ruff, matplotlib
uv run pytest                                     # ~5 s
uv run ruff check .
```

The analysis step additionally pulls pandas and scipy on demand
(`uv run --with pandas --with scipy ...`); they are not project dependencies.

## 2. Benchmark data

```bash
scripts/download_benchmark.sh   # ~8 MB of archives, ~1-2 min
```

This fetches the MovingAI MAPF archives into `data/downloads/` and extracts the
four maps used in the report (empty-32-32, random-32-32-20, den312d,
warehouse-10-20-10-2-1) with their 25 random scenarios into `data/maps/` and
`data/scens/`. `data/` is git-ignored.

## 3. Experiments

Commit first: every CSV row records the commit hash (`-dirty` if the working tree
has changes) and the reproducibility rules in `AGENTS.md` require it.

```bash
# Quick check that everything is wired up (~1 min):
uv run python scripts/run_benchmark.py --config scripts/configs/smoke.json \
    --out results/smoke.csv

# Full experiment (resumable; re-run the same command after an interruption):
uv run python scripts/run_benchmark.py --config scripts/configs/full.json \
    --out results/benchmark.csv --jobs 4
```

`scripts/configs/full.json` defines the experiment: 4 maps x 25 scenarios, CBS
and ECBS with `w` in {1.01, 1.05, 1.1, 1.2}, a 60 s timeout per run, and the agent
counts per map. Each (map, solver) stops at the first agent count where no
scenario is solved. The estimated upper bound is about 4 h with 4 jobs (not yet
measured end to end). `results/env.txt` records the machine, Python version,
commit, timeout and number of parallel jobs.

## 4. Tables and figures

```bash
uv run --with pandas --with scipy --extra visual python scripts/analyze.py \
    results/benchmark.csv --out results
```

| Output | Content |
|---|---|
| `results/tables/success.{csv,tex}`, `results/figures/success_<map>.pdf` | success rate by agent count |
| `results/tables/runtime.{csv,tex}`, `results/figures/runtime_<map>.pdf`, `runtime_loglog_<map>.pdf` | median runtime and IQR (unsolved = timeout) |
| `results/tables/quality.{csv,tex}` | SOC and `soc / lb` per solver and agent count |
| `results/tables/gap_vs_cbs.{csv,tex}` | ECBS SOC relative to optimal CBS on instances both solve |
| `results/tables/wilcoxon.{csv,tex}` | Wilcoxon signed-rank tests on paired runtimes |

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

## Hardware used

| Item | Value |
|---|---|
| CPU | Intel Core i5-10300H @ 2.50 GHz (4 cores, 8 threads) |
| RAM | 16 GB |
| OS | Ubuntu 22.04, Linux 6.8 |
| Python | CPython 3.15.2 (managed by uv) |

Runtimes depend on the machine and on `--jobs`; compare solvers only within one
`results/env.txt` setting.
