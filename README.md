# Optimal and Bounded-Suboptimal MAPF

Coursework project implementing and evaluating Conflict-Based Search (CBS) and a bounded-suboptimal MAPF solver (ECBS or EECBS) on MovingAI benchmarks.

## Project goals

- Find collision-free paths for multiple agents on a graph.
- Implement CBS with space-time A* low-level search as the optimal baseline.
- Implement ECBS or EECBS with focal search and a configurable suboptimality bound `w` in `[1.01, 1.2]`.
- Compare solution quality and runtime as map difficulty and agent count increase.

CBS is complete and optimal for the selected cost objective. The bounded-suboptimal solver should return solutions within its configured bound; the implementation and experiments will document the assumptions behind that guarantee.

## Evaluation plan

Use at least three MovingAI MAPF maps and 25 scenarios per agent-count level. Apply a 60-second timeout per scenario and report:

- Success rate and runtime.
- Sum of costs (SOC) and, where applicable, makespan.
- Suboptimality relative to the optimal solver on instances both solvers complete.
- Results by map, agent count, algorithm, and `w` value.

Keep benchmark inputs, experiment settings, and generated results identifiable and reproducible. The final report will describe timeout handling, cost definitions, and how optimal-reference solutions are obtained.

## Algorithm analysis

The report will discuss why optimal MAPF is NP-hard, the two-level CBS search and constraint-tree growth, and how focal search provides a bounded-suboptimal guarantee. Planned design techniques for analysis include conflict prioritization, bypassing, and symmetry reasoning; any implemented enhancements will be compared with an unenhanced baseline.

## Setup

This project uses [uv](https://docs.astral.sh/uv/) to create and manage the local Python environment. The environment is stored in `.venv/`, while dependency declarations live in `pyproject.toml` and the reproducible lockfile is `uv.lock`.

Install `uv` once if it is not already available:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Create or update the local environment with development and visualization dependencies:

```bash
uv sync --extra all
```

Run the automated checks:

```bash
uv run pytest
uv run ruff check .
```

Run the Matplotlib demonstration:

```bash
uv run python -m mapf.visualization
```

On Linux, the demo needs a GUI toolkit to open its animation window. Install Tk once at the system level:

```bash
sudo apt-get update
sudo apt-get install -y python3-tk
```

If the demo reports `FigureCanvasAgg is non-interactive`, Tk is not installed or no graphical desktop session is available. The `uv run` commands automatically use this project's `.venv`; manual activation is optional.

## Repository status

Initial project setup. Implementation language, team details, and solver selection (ECBS or EECBS) are to be finalized.

## References

- Sharon et al. (2015), *Conflict-Based Search for Optimal Multi-Agent Pathfinding*, Artificial Intelligence. [DOI](https://doi.org/10.1016/j.artint.2014.11.006)
- Stern et al. (2019), *Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks*. [arXiv:1906.08291](https://arxiv.org/abs/1906.08291)
- Li et al. (2021), *EECBS: A Bounded-Suboptimal Search for Multi-Agent Path Finding*, AAAI. [arXiv:2010.01367](https://arxiv.org/abs/2010.01367)
- [MovingAI MAPF benchmarks](https://movingai.com/benchmarks/mapf)
- [EECBS reference implementation](https://github.com/Jiaoyang-Li/EECBS)
