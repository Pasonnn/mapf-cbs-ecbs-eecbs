# Solver Conventions and Usage

This page records the conventions the implemented solvers follow (the "Implementation
gate" items in [mapf-theory.md](mapf-theory.md)) and how to run them.

## Conventions

| Topic | Convention |
|---|---|
| Graph | 4-connected grid from a MovingAI `.map`; `.`, `G`, `S` are free, every other character blocks. Actions: move N/S/E/W or wait. |
| Cells | One integer per cell, `cell = y * width + x` (`x` = column, `y` = row). `Grid.position(cell)` gives `(row, column)` for visualization. |
| Instances | First `k` lines of a MovingAI `.scen` (tab-separated, `x` = column, `y` = row). |
| Goal occupancy | Persistent: an agent stays at its goal forever after its last arrival. |
| Agent cost | Timestep of the **last** arrival at the goal (`len(path) - 1`; trailing waits at the goal are free). Every timestep before that costs 1, waits included. |
| Objective | Sum of costs (SOC). Makespan is reported separately. |
| Conflicts | Vertex (same cell, same timestep, including an agent parked at its goal) and edge-swap (`a: u -> v`, `b: v -> u` during `t -> t + 1`). Following and rotations are allowed. |
| Constraints | Vertex `(cell, t)`; edge `(from, to, t)` forbids being at `from` at `t` and at `to` at `t + 1`. |

Persistent goal occupancy makes "last arrival" the correct cost: a constraint on an
agent's goal at timestep `T` can force it to leave and return, so its first arrival
does not end its cost.

## Implemented solvers

- `mapf.low_level_astar.SpaceTimeAStar`: optimal single-agent space-time A*.
- `mapf.cbs.CBSSolver`: CBS (Sharon et al., 2015), optimal SOC, so `lb == soc`.
- `mapf.low_level_focal.FocalSpaceTimeSearch`: focal space-time search returning a
  path with `cost <= w * lower_bound` and `lower_bound <= optimal`, preferring paths
  with fewer conflicts (`ConflictAvoidanceTable`).
- `mapf.ecbs.ECBSSolver`: ECBS (Barer et al., 2014), focal search at both levels,
  `soc <= w * optimal` and the reported `lb <= optimal`. With `w = 1` it is optimal.
- `mapf.eecbs.EECBSSolver`: EECBS (Li, Ruml, Koenig, 2021): Explicit Estimation
  Search at the high level (CLEANUP by lower bound, OPEN by learned `f_hat`, FOCAL
  by learned `d_hat`), same guarantees as ECBS. Optional enhancements for ablation:
  `--prioritize-conflicts` (cardinal conflicts first, `mapf.mdd`), `--bypass`, and
  `--wdg` (weighted dependency graph heuristic, `mapf.wdg`). The CSV column
  `options` records them, e.g. `pc+bypass+wdg`.
- `mapf.validator.validate_solution`: independent checker. Every solver re-validates
  its returned solution (and ECBS its w-bound) unless Python runs with `-O`.

Each module starts with a docstring explaining its idea and guarantees.

## Running one instance

```bash
uv run python -m mapf.cli --map MAP.map --scen SCEN.scen --agents 10 --algo cbs \
    --timeout 60 --seed 0 --out results/run.csv --paths results/paths.json
```

Each run appends exactly one CSV row (writing the header to a new or empty file):

`map, scen, k, algo, w, solved, runtime_s, soc, lb, subopt, ct_generated,
ct_expanded, ll_expanded, peak_mem_kb, seed, makespan, timeout_s, commit,
options`

- Unsolved runs (timeout or unsolvable) have `solved=0` and empty `soc`, `lb`,
  `subopt`, `makespan`.
- `w` is recorded as `1.0` for CBS, which ignores `--w`; `--w` must be `>= 1`.
- For ECBS, `lb` is the high-level lower bound at termination, so `subopt = soc / lb`
  is a proven upper bound on the true suboptimality.
- `commit` is the short hash, suffixed `-dirty` when tracked files are modified.
- Argument or input errors exit with code 2 and write no row.

`--paths` writes JSON with `obstacles` and `paths` as `(row, column)` lists, matching
`mapf.visualization.animate_paths`.

## Tests

```bash
uv run pytest
```

Small hand-drawn maps live in `tests/data/`. `tests/test_cbs.py` checks CBS against a
brute-force joint-space A* on random instances (`k <= 4`) and requires the SOC to
match exactly.

## Benchmarks

```bash
scripts/download_benchmark.sh                       # data/maps, data/scens (git-ignored)
uv run python scripts/run_benchmark.py --config scripts/configs/smoke.json \
    --out results/smoke.csv                         # ~1 minute
uv run python scripts/run_benchmark.py --config scripts/configs/full.json \
    --out results/benchmark.csv --jobs 4            # several hours, resumable
uv run --with pandas --with scipy --extra visual python scripts/analyze.py \
    results/benchmark.csv --out results             # results/tables, results/figures
```

- `full.json`: empty-32-32, random-32-32-20, den312d, warehouse-10-20-10-2-1;
  scenarios 1-25; CBS and ECBS with `w` in {1.01, 1.05, 1.1, 1.2}; 60 s timeout.
  Agent counts per map are listed in the config. Each (map, solver) stops at the
  first `k` where no scenario is solved, so the worst case is roughly
  `groups x 2 failing levels x 25 runs x 60 s / jobs`, about 4 h with 4 jobs.
- Runs execute in separate processes. `peak_mem_kb` is the child's `ru_maxrss`;
  runs still alive 10 s after the timeout are killed and recorded as unsolved.
- Re-running the same command skips runs already in the CSV.
- `results/env.txt` records the commit, Python version, CPU, RAM, jobs and timeout.
  Parallel jobs share the CPU, so keep `--jobs` at or below the physical core count
  and report it with the results.
- `analyze.py` counts unsolved runs as the timeout when computing runtime
  quantiles and Wilcoxon tests, and shows a median only when at least half of the
  runs are solved.
