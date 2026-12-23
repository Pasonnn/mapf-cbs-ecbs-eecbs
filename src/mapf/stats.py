
"""Counters and result object shared by all solvers."""

import sys
from dataclasses import dataclass, field

from mapf.instance import Path

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
else:
    import resource


@dataclass
class SolverStats:
    solved: bool = False
    timed_out: bool = False
    runtime_s: float = 0.0
    soc: int = -1
    lb: int = -1
    makespan: int = -1
    ct_generated: int = 0
    ct_expanded: int = 0
    ll_expanded: int = 0
    ll_generated: int = 0
    ll_calls: int = 0
    bypasses: int = 0
    peak_mem_kb: int = -1


@dataclass
class SolverResult:
    paths: list[Path] = field(default_factory=list)
    stats: SolverStats = field(default_factory=SolverStats)


def peak_memory_kb() -> int:
    """Peak RAM (RSS) of the process in kB."""
    if sys.platform == "win32":
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)

        get_process = kernel32.GetCurrentProcess
        get_process.restype = wintypes.HANDLE

        get_memory = psapi.GetProcessMemoryInfo
        get_memory.argtypes = [
            wintypes.HANDLE,
            ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
            wintypes.DWORD,
        ]
        get_memory.restype = wintypes.BOOL

        if not get_memory(
            get_process(),
            ctypes.byref(counters),
            counters.cb,
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        return counters.PeakWorkingSetSize // 1024

    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return usage // 1024 if sys.platform == "darwin" else usage
