# Optimal and Bounded-Suboptimal MAPF

Coursework project implementing and evaluating Conflict-Based Search (CBS) and a bounded-suboptimal MAPF solver (ECBS or EECBS) on MovingAI benchmarks.

## Project topic

This project follows **Topic 9: Optimal and bounded-suboptimal MAPF: CBS, ECBS, EECBS** from the CO5115 project-topic specification.

The project finds collision-free paths for multiple agents on a graph. It implements CBS with space-time A* as the optimal baseline, then ECBS or EECBS with focal search and a configurable suboptimality bound `w` in `[1.01, 1.2]`. Evaluation uses MovingAI MAPF benchmarks, increasing agent counts, fixed timeouts, success rate, runtime, sum-of-costs, makespan, and suboptimality.

See [the project-topic guide](docs/project-topic.md) for the scope, required theory, implementation stages, and evaluation plan.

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

## Documentation

- [Setup and development guide](docs/setup.md)

## Repository status

Initial project setup. Implementation language, team details, and solver selection (ECBS or EECBS) are to be finalized.

## References

- Sharon et al. (2015), *Conflict-Based Search for Optimal Multi-Agent Pathfinding*, Artificial Intelligence. [DOI](https://doi.org/10.1016/j.artint.2014.11.006)
- Stern et al. (2019), *Multi-Agent Pathfinding: Definitions, Variants, and Benchmarks*. [arXiv:1906.08291](https://arxiv.org/abs/1906.08291)
- Li et al. (2021), *EECBS: A Bounded-Suboptimal Search for Multi-Agent Path Finding*, AAAI. [arXiv:2010.01367](https://arxiv.org/abs/2010.01367)
- [MovingAI MAPF benchmarks](https://movingai.com/benchmarks/mapf)
- [EECBS reference implementation](https://github.com/Jiaoyang-Li/EECBS)
