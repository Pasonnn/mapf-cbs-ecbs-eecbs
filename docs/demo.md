# Demo

## Watch

| Clip | What to look for |
| --- | --- |
| [Captioned walkthrough (55 s)](media/mapf-demo.mp4) | Two agents use the passing pocket, then CBS reaches the cutoff without it. The final segment is a MovingAI **smoke** run, not the full benchmark. [Transcript](#walkthrough-transcript). |
| [Three-agent EECBS crossing (8 s)](media/three-agent-crossing.mp4) | Agents starting on the right, top and left enter the center at ticks 1, 2 and 3 respectively. SOC is 9 and makespan is 4. |
| [CBS vs. ECBS on MovingAI (22.5 s)](media/movingai-cbs-vs-ecbs.mp4) | The same map and tasks replay side by side. CBS returns SOC 435; ECBS at `w=1.2` returns 436 while expanding fewer constraint-tree nodes. This is one case, not a general speedup claim. |

![CBS replay of two agents passing in a corridor with a side pocket](media/corridor-swap.gif)

If a clip does not play in the repository viewer, download it or open the local
file under `docs/media/`.

## Run it locally

From the repository root with [uv and Python installed](setup.md):

```bash
scripts/demo.sh
```

No MovingAI download is needed for this example. The script uses two hand-built
fixtures in [`tests/data/`](../tests/data/). It prints a solver comparison and
creates a new `results/demo.*/` folder on each run:

| Output | What it shows |
| --- | --- |
| `cbs.gif`, `ecbs.gif`, `eecbs.gif` | Real solver paths; circles are agents, squares are goals, black cells are walls. |
| `cbs.json`, `ecbs.json`, `eecbs.json` | The same paths as `(row, column)` sequences, one position per timestep. |
| `solved.csv` | SOC, lower bound, makespan, expanded nodes, and runtime for all three solvers. |
| `timeout.csv` | CBS at a 0.3 s cutoff when the side pocket is removed. Expect `solved=0` and empty cost fields. |

## Choose a map and agents

Run the three-agent crossing without downloading benchmark data:

```bash
scripts/demo.sh \
    --map tests/data/open_3x3.map --scen tests/data/open_3x3.scen \
    --agents 3 --algo eecbs --w 1.2 --prioritize-conflicts --bypass --wdg
```

The script prints the replay path. Open `replay.gif` in a browser; add `--video`
for `replay.mp4` when FFmpeg is on `PATH`. Each custom run keeps its metrics in
`run.csv` and, if solved, its paths in `paths.json`. Unsolved runs have no replay.
The demo defaults to a 10 s solver budget and seed 0; override them with `--timeout`
and `--seed`. Toggle the three EECBS switches to compare variants; this small
crossing is not an ablation study. The grid shows up to 1,000,000 cells.

- Change `--agents` to take the first K tasks from the scenario. For custom
  tasks, copy and edit `tests/data/open_3x3.scen`. After `version 1`, each row is
  `bucket map width height start_x start_y goal_x goal_y reference_distance`.
  Use zero-based coordinates (`x` is column, `y` is row from the top). Choose
  distinct starts and distinct goals on passable cells; the last field is for
  reference and does not guide the solver.
- Change `--map` and `--scen` together. For a hand-drawn map, copy
  `tests/data/open_3x3.map`, use `.` for open cells and `@` for walls, and update the
  dimensions in both files. The name in a scenario row should match its map.

To replay without solving again, substitute your run directory below. Omit
`--save` and `MPLBACKEND=Agg` to open a window on a desktop with a GUI backend.

```bash
MPLBACKEND=Agg uv run --locked --extra visual python -m mapf.visualization \
    results/demo.XXXXXX/paths.json --interval 300 --save results/faster.gif
```

## Reproduce the MovingAI comparison

```bash
scripts/download_benchmark.sh
map=data/maps/random-32-32-20.map
scen=data/scens/random-32-32-20-random-14.scen
for algo in cbs ecbs; do
    scripts/demo.sh --map "$map" --scen "$scen" --agents 20 --algo "$algo" \
        --w 1.2 --timeout 60 --seed 0
done
```

Both replays use scenario 14 and the first 20 agents. CBS ignores `--w` and
records `1.0`. Both finish at tick 38. CBS expands 2,702 constraint-tree nodes;
ECBS expands 1 in this example. The ECBS cost is `436 / 435 ≈ 1.0023` times the
CBS optimum (about 0.23% higher); the setting `w=1.2` is a bound, not the expected
cost increase. Add `--video` to export each run as MP4. Keep the saved clips ready
so the presentation does not depend on downloading or solving during recording.

## Presentation checklist

The [CO5115 brief, Topic 9 and §§6.1–6.2](https://github.com/Pasonnn/mapf-cbs-ecbs-eecbs/blob/536cdc342cba9557d26a8198b963fbcd91290d9c/docs/course-materials/Advanced_Algorithms_Project_Topics_EN.pdf)
requires a **15–20 minute team video**. Each member presents their own part for
at least five minutes with their name on screen. Include a demo or illustrative
results. These clips are inserts, not the team submission. Submit the final
video file or a no-login link; this repository is private.

- **Explain the algorithms.** Use the pocket or crossing to show vertex conflicts,
  edge swaps, CBS branching and space-time A*. Explain why CBS is optimal, why
  MAPF is NP-hard, how the constraint tree can grow, and how ECBS enforces its
  focal-search bound. See [MAPF theory](mapf-theory.md).
- **Show the experiment.** Topic 9 requires CBS and ECBS or EECBS at
  `w=1.01–1.2`, at least three MovingAI maps, increasing agent counts, 25
  scenarios per level, and a 60 s cutoff. Use the
  [audited four-map CBS/ECBS run](verification.md#full-movingai-benchmark) to show
  success rate, runtime, SOC and suboptimality. The single replay illustrates
  the trade-off; it does not replace the benchmark or comparison with the paper.
- **Reproduce the evidence.** Show a command from the README, the fixed seed and
  [test assertions](verification.md#what-the-tests-establish). The solver tests
  establish more than the clips do. Present EECBS separately from the full sweep,
  and check that graders can access the README and source.

## Walkthrough transcript

1. **0:06 — Solve the swap.** Blue starts on the left, orange on the right. From
   timestep 2 to 3, blue moves down from `(1, 0)` to `(1, 1)` while orange moves
   left from `(2, 0)` to `(1, 0)` in plot `(x, y)` coordinates. Orange enters the
   cell blue just left; neither agent moves diagonally or swaps an edge. The last
   arrivals are at timesteps 7 and 4, so SOC is 11 and the makespan is 7.
2. **0:19 — Read the solver comparison.** CBS finds the optimal cost of 11; ECBS and
   EECBS return the same cost at `w=1.2` in this case. Compare the lower bounds
   and expanded constraint-tree nodes. One case does not establish a speedup.
3. **0:28 — Remove the pocket.** The same swap is impossible in a straight hallway.
   The solver reaches the short cutoff, records an unsolved row, and publishes
   no path or cost. In general, a timeout does not prove infeasibility.
4. **0:36 — Check correctness.** The test run covers collisions, legal moves, known
   optima, bounded costs, timeouts, CSVs and GIF export. The exact test command
   and the limits of the evidence are in [Verification](verification.md).
5. **0:45 — Run a benchmark smoke test.** CBS and ECBS solve 18 small MovingAI runs
   on one map at 5, 10, and 15 agents. The analysis writes success, runtime, and
   cost comparisons. This is a pipeline check, not the four-map experiment.
   Follow [Reproduction](reproduce.md) to run both.
