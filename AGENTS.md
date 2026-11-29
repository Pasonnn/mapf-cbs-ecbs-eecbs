# Contribution Rules

## Scope

This repository implements and evaluates CBS, ECBS, and EECBS for multi-agent path finding. Keep algorithmic changes reproducible and separate from benchmark or documentation changes.

## Documentation structure

Keep the root `README.md` short. Put setup, development, architecture, usage, and other living documentation in focused files under `docs/`, then link to them from the README. Keep the final report separate from this rule; its required structure takes priority.

## Before changing code

1. Read `README.md` and the relevant source, test, and benchmark files.
2. State the smallest change that solves the task.
3. Check existing conventions before adding dependencies, abstractions, or configuration.

## Branches and pull requests

- Never commit directly to `main`.
- Create one branch per focused change:
  - `feat/<short-name>` for new behavior
  - `fix/<short-name>` for corrections
  - `docs/<short-name>` for documentation
  - `exp/<short-name>` for experiments or benchmark work
- Open a pull request for every branch. Do not combine unrelated changes.
- Keep commits small and use imperative subjects, for example `Add CBS conflict tests`.
- Explain the problem, approach, validation, and benchmark impact in the pull request.

## Reproducibility

- Do not commit downloaded benchmark data, generated plots, logs, or large result files unless explicitly required.
- Record map names, scenario IDs, agent counts, solver, bound `w`, timeout, seed, and commit when adding results.
- Preserve deterministic behavior where possible. Document unavoidable randomness.
- Do not claim an optimality or bounded-suboptimality guarantee without tests or evidence supporting the claim.

## Validation

Before opening a pull request:

- Run the narrowest relevant tests or executable checks.
- Run formatting, linting, or type checks when configured.
- For solver changes, validate collision-free paths, cost accounting, timeout handling, and at least one small reproducible instance.
- Report commands and results in the pull request.

## Review standards

Reviewers should reject unrelated scope, undocumented experiment settings, untested solver behavior, and changes that make results impossible to reproduce. Prefer the smallest correct implementation over speculative framework code.
