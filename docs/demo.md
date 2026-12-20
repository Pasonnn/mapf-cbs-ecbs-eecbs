# Demo

[Watch the 55-second walkthrough (MP4)](media/mapf-demo.mp4) ·
[Download the video](https://github.com/Pasonnn/mapf-cbs-ecbs-eecbs/raw/refs/heads/main/docs/media/mapf-demo.mp4)

The captioned walkthrough shows actual solver output, tests, and a MovingAI
smoke run. The source commit is shown in the video, and the
[transcript](#walkthrough-transcript) also works without watching it.

![CBS replay of two agents passing in a corridor with a side pocket](media/corridor-swap.gif)

The [CO5115 brief, §6.1](https://github.com/Pasonnn/mapf-cbs-ecbs-eecbs/blob/536cdc342cba9557d26a8198b963fbcd91290d9c/docs/course-materials/Advanced_Algorithms_Project_Topics_EN.pdf)
requires a **15–20 minute team presentation** with a demo **or** illustrative
results. Every member presents their own part for at least 5 minutes, with their
name shown. This clip can be used in the presentation; it is not the presentation.
The course accepts a video file or a link viewable without login. This repository
is private, so submit the final presentation file or host it at a no-login link.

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

To solve and animate another instance, replace the map, scenario, or solver:

```bash
mkdir -p results/custom
uv run --locked python -m mapf.cli \
    --map tests/data/tiny_6x4.map --scen tests/data/tiny_6x4.scen \
    --agents 3 --algo ecbs --w 1.1 --timeout 10 --seed 0 \
    --out results/custom/solver.csv --paths results/custom/paths.json
MPLBACKEND=Agg uv run --locked --extra visual python -m mapf.visualization \
    results/custom/paths.json --save results/custom/paths.gif
```

Omit `--save` and `MPLBACKEND=Agg` to open a window on a desktop with a GUI
backend. On a headless machine, keep `--save` and open the GIF locally.
For EECBS feature comparisons, run `--algo eecbs` with or without
`--prioritize-conflicts`, `--bypass`, and `--wdg`.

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
