# Project Topic: Optimal and Bounded-Suboptimal MAPF

This project follows **Topic 9: Optimal & bounded-suboptimal MAPF: CBS, ECBS, EECBS** in `docs/course-materials/Advanced_Algorithms_Project_Topics_EN.pdf`.

## Problem

Given a graph and `k` agents, find collision-free paths from each start to its goal. The primary cost is sum-of-costs; makespan is also reported. A solution must avoid both vertex conflicts and edge-swap conflicts.

## Required algorithms

1. **CBS**: two-level search with a constraint tree and space-time A* low-level planning. CBS is the complete and optimal baseline for the selected cost objective.
2. **ECBS or EECBS**: bounded-suboptimal focal-search variant with `w` in `[1.01, 1.2]`. The implementation and evaluation must verify the claimed cost bound under the documented assumptions.

Implementation starts only after the theory, data model, collision rules, and cost definitions are discussed and approved.

## Evaluation scope

Use MovingAI MAPF benchmarks with at least three maps, increasing agent counts, and 25 scenarios per agent-count level. Use a 60-second timeout per scenario. Report:

- Success rate.
- Runtime.
- Sum-of-costs and makespan.
- Suboptimality relative to CBS or a documented lower bound.
- For analysis: constraint-tree size and relevant search statistics.

Optional extensions such as conflict prioritization, bypass, symmetry reasoning, WDG heuristics, or k-robust MAPF are out of scope until the required algorithms are complete.

## Course connection

The course topics support the project through graph algorithms, shortest-path search, dynamic programming/state-space reasoning, NP-hardness, approximation guarantees, branch-and-bound ideas, and experimental algorithm analysis. ACO and other metaheuristics are reference material, not the selected project topic.

## Current status

- Visualization foundation: complete.
- Course materials: collected and organized.
- Solver implementation: intentionally paused until the algorithm design is discussed and approved.
