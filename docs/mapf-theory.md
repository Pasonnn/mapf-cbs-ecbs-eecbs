# MAPF Theory Foundation

This document records the theory to agree on before implementation. The project follows Topic 9 from the CO5115 project-topic specification.

## Formal problem

A MAPF instance is a graph `G = (V, E)` and agents `a_i`, each with a start `s_i` and goal `g_i`. At each discrete timestep, an agent may move along an edge or wait. A solution is a path for every agent that reaches its goal without conflicts.

## Conflicts

- **Vertex conflict:** two agents occupy the same vertex at the same timestep.
- **Edge-swap conflict:** two agents traverse the same undirected edge in opposite directions during one timestep.

The implementation must define whether agents remain at their goals after arrival. The planned convention is persistent goal occupancy, so another agent cannot enter an occupied goal vertex.

## Objectives

- **Sum-of-costs (SOC):** sum of individual path costs, normally the number of timesteps until each agent first reaches its goal.
- **Makespan:** the largest individual arrival time.

CBS will use one selected primary objective consistently. The other objective will be reported separately where supported.

## CBS theory

CBS has two levels:

1. The high level stores a constraint set and one path per agent. It detects the first conflict and branches by adding a constraint for one of the conflicting agents.
2. The low level replans only the constrained agent using space-time A*, treating `(vertex, timestep)` as a state and rejecting forbidden vertex or edge transitions.

The high-level constraint tree is complete because every conflict branch forbids one of the two conflicting choices. With an optimal low-level search and the correct high-level ordering for the selected objective, CBS returns an optimal solution.

## ECBS and EECBS

ECBS/EECBS replace strict best-first selection with focal search. The focal list contains nodes whose lower-bound cost is within `w` times the minimum open lower bound. A secondary rule selects among those nodes. The intended guarantee is solution cost at most `w` times the optimal cost, subject to the documented lower-bound and search assumptions.

The project will choose ECBS or EECBS only after comparing the course scope, references, and implementation complexity. It will not claim a bound before adding a focused verification test.

## Evaluation requirements

Use MovingAI MAPF benchmarks with at least three maps, increasing agent counts, 25 scenarios per agent-count level, and a 60-second timeout per scenario. Report success rate, runtime, SOC, makespan, suboptimality, and search statistics such as constraint-tree size.

## Implementation gate

Before code changes, agree on:

1. Graph and instance representation.
2. Persistent or non-persistent goal occupancy.
3. Primary objective: SOC or makespan.
4. Conflict detection and constraint semantics.
5. ECBS versus EECBS.
6. Reproducible benchmark and timeout protocol.
