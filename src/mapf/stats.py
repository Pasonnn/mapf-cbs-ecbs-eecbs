"""Search statistics and solver results."""

import resource
import sys
from dataclasses import dataclass, field

from mapf.instance import Path


@dataclass
class SolverStats:
    solved: bool = False
    timed_out: bool = False
    runtime_s: float = 0.0
    soc: int = -1  # sum of costs of the returned solution; -1 if unsolved
    lb: int = -1  # proven lower bound on the optimal sum of costs; -1 if none
    makespan: int = -1  # largest individual cost; -1 if unsolved
    ct_generated: int = 0  # constraint-tree nodes created, root included
    ct_expanded: int = 0  # constraint-tree nodes popped from OPEN
    ll_expanded: int = 0  # low-level nodes expanded over all calls
    ll_generated: int = 0
    ll_calls: int = 0
    bypasses: int = 0  # EECBS: expansions resolved by adopting a child's path
    peak_mem_kb: int = -1  # peak resident memory of the process


@dataclass
class SolverResult:
    paths: list[Path] = field(default_factory=list)  # empty when unsolved
    stats: SolverStats = field(default_factory=SolverStats)


def peak_memory_kb() -> int:
    """Peak resident set size of this process in kB (ru_maxrss)."""
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return usage // 1024 if sys.platform == "darwin" else usage  # macOS uses bytes
