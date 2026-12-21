# Solver Conventions and Usage

This page explains the implemented solvers, their conventions, and how to run them.
See [MAPF theory](mapf-theory.md) for the search ideas.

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
- `w` is recorded as `1.0` for CBS, which ignores `--w`; `--w` must be finite
  and `>= 1`. `--timeout` must be positive and finite (seconds).
- For ECBS, `lb` is the high-level lower bound at termination, so `subopt = soc / lb`
  is a proven upper bound on the true suboptimality.
- `commit` is the short hash, suffixed `-dirty` when tracked files are modified.
- Argument or input errors exit with code 2 and write no row.

On success `--paths` writes JSON with `shape: [height, width]`, plus `obstacles`
and `paths` as `(row, column)` lists. The replayer still accepts exports without
`shape`, inferring the grid dimensions from the coordinates.

## Tests

See [Verification](verification.md) for the full command, coverage, and limits of
what each check establishes. See [Demo](demo.md) to animate CLI output.

## Benchmarks

See [Reproduction](reproduce.md) for downloading MovingAI inputs, the smoke and
full configurations, analysis outputs, and the optional reference check.
