# MAPF Theory Foundation

This guide introduces the search ideas used in CO5115 Topic 9. The [solver guide](solver.md) records the implementation conventions, and [Verification](verification.md) explains how the solvers are checked.

## Formal problem

A MAPF instance is a graph `G = (V, E)` and agents `a_i`, each with a start `s_i` and goal `g_i`. At each discrete timestep, an agent may move along an edge or wait. A solution is a path for every agent that reaches its goal without conflicts.

## Conflicts

- **Vertex conflict:** two agents occupy the same vertex at the same timestep.
- **Edge-swap conflict:** two agents traverse the same undirected edge in opposite directions during one timestep.

Agents stay at their goals after their last arrival. Another agent cannot enter an occupied goal vertex.

## Objectives

- **Sum of costs (SOC):** sum of the agents' last-arrival times. This is the objective minimized by CBS. Waiting before the last arrival costs one timestep; waiting afterward is free.
- **Makespan:** the largest last-arrival time. The solvers report it but do not optimize it.

## CBS theory

CBS has two levels:

1. The high level stores a constraint set and one path per agent. It detects the first conflict and branches by adding a constraint for one of the conflicting agents.
2. The low level replans only the constrained agent using space-time A*, treating `(vertex, timestep)` as a state and rejecting forbidden vertex or edge transitions.

The high-level constraint tree is complete because every conflict branch forbids one of the two conflicting choices. With an optimal low-level search and the correct high-level ordering for the selected objective, CBS returns an optimal solution.

## ECBS and EECBS

ECBS keeps a lower bound `LB` on the optimal SOC. At the high level, its focal queue admits candidates whose current path cost is at most `w * LB` and prefers fewer conflicts. If ECBS returns a collision-free candidate from this queue, its cost is at most `w * optimal`.

EECBS uses estimates to guide the order of exploration, while the lower bound still controls which solutions can be returned. The main benchmark compares CBS with ECBS; EECBS is an extension.

## Evaluation requirements

Use MovingAI MAPF benchmarks with at least three maps, increasing agent counts, 25 scenarios per agent-count level, and a 60-second timeout per scenario. Report success rate, runtime, SOC, makespan, suboptimality, and search statistics such as constraint-tree size.

See [Reproduction](reproduce.md) for the exact maps, scenarios, weights and timeout protocol.
