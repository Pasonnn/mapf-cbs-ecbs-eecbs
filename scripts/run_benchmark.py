"""Run a grid of MAPF solver runs and append one CSV row per run.

Usage::

    uv run python scripts/run_benchmark.py --config scripts/configs/full.json \\
        --out results/benchmark.csv [--jobs 4]

Config (JSON)::

    {
      "data_dir": "data",              # maps/<map>.map, scens/<map>-<type>-<id>.scen
      "scen_type": "random",
      "timeout_s": 60,
      "seed": 0,
      "jobs": 4,                       # parallel runs (overridden by --jobs)
      "solvers": [{"algo": "cbs"}, {"algo": "ecbs", "w": 1.1},
                  {"algo": "eecbs", "w": 1.1, "options": ["pc", "bypass", "wdg"]}],
      "maps": [{"name": "random-32-32-20", "scen_ids": [1, 2, 3],
                "agents": [5, 10, 15]}]
    }

Behavior:

- Each run is ``python -m mapf.cli`` in its own process. The solver stops itself at
  ``timeout_s``; if the process is still alive ``KILL_GRACE_S`` later it is killed
  and recorded as unsolved. Other worker failures stop the sweep without a row
  for the failed run.
- Peak memory is the child's ``ru_maxrss`` from ``os.wait4`` (kB on Linux), so it is
  recorded even for killed runs.
- Resumable with matching settings and environment: runs already in the CSV
  are skipped.
- Early stop per (map, algo, w, options): agent counts are processed in increasing
  order and once the success rate at some k is 0, larger k are skipped for that group.
- Run settings and environment are recorded once in ``<output>.env.txt``.
"""

import argparse
import csv
import hashlib
import json
import math
import os
import platform
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from mapf.cli import CSV_COLUMNS, current_commit  # noqa: E402

KILL_GRACE_S = 10.0


class WorkerError(RuntimeError):
    """The solver process did not complete a valid benchmark run."""


def windows_peak_memory_kb(
    process: subprocess.Popen, timeout_s: float
) -> tuple[int, bool]:
    """Return the child's peak working set in kB and whether the watchdog fired."""
    import ctypes
    from ctypes import wintypes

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

    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    get_memory = psapi.GetProcessMemoryInfo
    get_memory.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
        wintypes.DWORD,
    ]
    get_memory.restype = wintypes.BOOL

    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(counters)
    peak_kb = 0

    deadline = time.monotonic() + KILL_GRACE_S + timeout_s

    while process.poll() is None:
        if get_memory(
            process._handle,
            ctypes.byref(counters),
            counters.cb,
        ):
            peak_kb = max(
                peak_kb,
                counters.PeakWorkingSetSize // 1024,
            )

        if time.monotonic() >= deadline:
            process.kill()
            return peak_kb, process.wait() == 1  # Windows Popen.kill exit code

        time.sleep(0.02)

    return peak_kb, False


@dataclass(frozen=True)
class Run:
    map_path: Path
    scen_path: Path
    k: int
    algo: str
    w: float  # 1.0 for CBS, which is how the CLI records it
    seed: int
    options: tuple[str, ...] = ()  # EECBS switches: "pc", "bypass", "wdg"

    @property
    def options_label(self) -> str:
        """Same label as the CLI's ``options`` column (fixed order)."""
        return "+".join(
            name for name in ("pc", "bypass", "wdg") if name in self.options
        )

    @property
    def key(self) -> tuple:
        return (self.map_path.name, self.scen_path.name, self.k, self.algo, self.w,
                self.seed, self.options_label)  # fmt: skip


OPTION_FLAGS = {"pc": "--prioritize-conflicts", "bypass": "--bypass", "wdg": "--wdg"}


def row_key(row: dict) -> tuple:
    return (row["map"], row["scen"], int(row["k"]), row["algo"], float(row["w"]),
            int(row["seed"]), row.get("options") or "")  # fmt: skip


def load_existing(out_csv: Path, timeout_s: float, commit: str) -> dict[tuple, bool]:
    """Already finished runs: key -> solved, if their receipt agrees."""
    if not out_csv.exists() or out_csv.stat().st_size == 0:
        return {}
    solved = {}
    with out_csv.open(newline="") as file:
        for row in csv.DictReader(file):
            if float(row["timeout_s"]) != timeout_s or row["commit"] != commit:
                raise ValueError("existing CSV has a different timeout or commit")
            solved[row_key(row)] = row["solved"] == "1"
    return solved


def execute(run: Run, timeout_s: float) -> dict:
    """Run one instance in a child process and return its CSV row."""
    with tempfile.TemporaryDirectory() as tmp:
        row_csv = Path(tmp) / "row.csv"
        stderr_path = Path(tmp) / "stderr.txt"
        command = [
            sys.executable, "-m", "mapf.cli",
            "--map", str(run.map_path), "--scen", str(run.scen_path),
            "--agents", str(run.k), "--algo", run.algo, "--w", str(run.w),
            "--timeout", str(timeout_s), "--seed", str(run.seed),
            "--out", str(row_csv),
            *(OPTION_FLAGS[name] for name in run.options),
        ]  # fmt: skip
        env = dict(os.environ, PYTHONPATH=str(REPO / "src"))
        started = time.perf_counter()

        with stderr_path.open("w") as stderr:
            process = subprocess.Popen(
                command, stdout=subprocess.DEVNULL, stderr=stderr, env=env
            )

            if sys.platform == "win32":
                usage_kb, killed_by_watchdog = windows_peak_memory_kb(
                    process, timeout_s
                )
            else:
                watchdog_fired = threading.Event()

                def kill() -> None:
                    watchdog_fired.set()
                    process.kill()

                killer = threading.Timer(timeout_s + KILL_GRACE_S, kill)
                killer.start()
                try:
                    _, status, usage = os.wait4(process.pid, 0)
                    process.returncode = os.waitstatus_to_exitcode(status)
                    usage_kb = usage.ru_maxrss
                finally:
                    killer.cancel()
                killed_by_watchdog = (
                    process.returncode == -signal.SIGKILL and watchdog_fired.is_set()
                )

        elapsed = time.perf_counter() - started

        if process.returncode == 0 and row_csv.exists():
            with row_csv.open(newline="") as file:
                row = next(csv.DictReader(file), None)
            if row is None:
                raise WorkerError(f"{run.key}: solver CSV contains no row")
        elif killed_by_watchdog:
            print(f"  killed after timeout: {run.key}", file=sys.stderr)
            row = {column: "" for column in CSV_COLUMNS}
            row.update(
                map=run.map_path.name, scen=run.scen_path.name, k=run.k,
                algo=run.algo, w=run.w, solved=0, runtime_s=f"{elapsed:.6f}",
                seed=run.seed, timeout_s=timeout_s, commit=current_commit(),
                options=run.options_label,
            )  # fmt: skip
        else:
            stderr_tail = stderr_path.read_text(errors="replace").strip()[-500:]
            raise WorkerError(
                f"{run.key}: worker exited {process.returncode} without a usable result"
                f"\n{stderr_tail}"
            )

        row["peak_mem_kb"] = usage_kb
        return row


def append_rows(out_csv: Path, rows: list[dict]) -> None:
    write_header = not out_csv.exists() or out_csv.stat().st_size == 0
    with out_csv.open("a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def run_environment(
    config_sha256: str, data_dir: Path, jobs: int, timeout_s: float
) -> dict[str, str]:
    """Settings and environment that must match when resuming."""
    cpu = "unknown"
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    except OSError:
        cpu = platform.processor() or "unknown"
    ram = "unknown"
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal"):
                ram = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "git_commit": current_commit(),
        "python": f"{platform.python_implementation()} {platform.python_version()}",
        "python_compiler": platform.python_compiler(),
        "platform": platform.platform(),
        "cpu": cpu,
        "logical_cpus": str(os.cpu_count()),
        "ram": ram,
        "config_sha256": config_sha256,
        "data_dir": str(data_dir),
        "parallel_jobs": str(jobs),
        "timeout_s": str(timeout_s),
    }


def build_groups(config: dict, data_dir: Path) -> dict[tuple, list[list[Run]]]:
    """(map, algo, w) -> runs grouped by agent count, smallest k first."""
    groups: dict[tuple, list[list[Run]]] = {}
    scen_type, seed = config.get("scen_type", "random"), config.get("seed", 0)
    for map_config in config["maps"]:
        name = map_config["name"]
        map_path = data_dir / "maps" / f"{name}.map"
        if not map_path.exists():
            sys.exit(f"missing {map_path}; run scripts/download_benchmark.sh {name}")
        scen_paths = [
            data_dir / "scens" / f"{name}-{scen_type}-{scen_id}.scen"
            for scen_id in map_config["scen_ids"]
        ]
        for solver in config["solvers"]:
            algo = solver["algo"]
            w = 1.0 if algo == "cbs" else float(solver["w"])
            options = tuple(solver.get("options", ()))
            unknown = set(options) - set(OPTION_FLAGS)
            if unknown or (options and algo != "eecbs"):
                sys.exit(f"invalid options {options} for {algo}")
            levels = [
                [Run(map_path, scen, k, algo, w, seed, options) for scen in scen_paths]
                for k in sorted(map_config["agents"])
            ]
            label = "+".join(o for o in ("pc", "bypass", "wdg") if o in options)
            groups[(name + ".map", algo, w, label)] = levels
    return groups


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a MAPF benchmark grid.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="CSV to append to")
    parser.add_argument("--jobs", type=int, help="parallel runs (default: config)")
    parser.add_argument("--data-dir", type=Path, help="default: config data_dir")
    args = parser.parse_args(argv)

    config_bytes = args.config.read_bytes()
    config = json.loads(config_bytes)
    data_dir = (args.data_dir or (REPO / config.get("data_dir", "data"))).resolve()
    timeout_s = float(config.get("timeout_s", 60))
    jobs = args.jobs if args.jobs is not None else int(config.get("jobs", 1))
    if not math.isfinite(timeout_s) or timeout_s <= 0 or jobs < 1:
        parser.error("timeout_s must be positive and finite, and jobs must be >= 1")

    # ponytail: Record the input directory, not its contents. Add file checksums
    # if resuming with mutable datasets becomes a supported workflow.
    env = run_environment(
        hashlib.sha256(config_bytes).hexdigest(), data_dir, jobs, timeout_s
    )
    receipt = args.out.with_name(args.out.name + ".env.txt")
    try:
        if receipt.exists():
            recorded = dict(
                line.split(": ", 1) for line in receipt.read_text().splitlines()
            )
            changed = [key for key, value in env.items() if recorded.get(key) != value]
            if changed:
                raise ValueError(f"changed {', '.join(changed)}")
        elif args.out.exists() and args.out.stat().st_size:
            raise ValueError(f"missing {receipt.name}")
        solved = load_existing(args.out, timeout_s, env["git_commit"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"cannot resume: {error}; use a new --out")

    groups = build_groups(config, data_dir)
    if not receipt.exists():
        receipt.parent.mkdir(parents=True, exist_ok=True)
        started = datetime.now(UTC).isoformat(timespec="seconds")
        details = "".join(f"{name}: {value}\n" for name, value in env.items())
        with receipt.open("x") as file:
            file.write(f"date_utc: {started}\nconfig: {args.config}\n{details}")
    active = set(groups)
    lock = threading.Lock()

    def run_and_record(run: Run) -> None:
        row = execute(run, timeout_s)
        with lock:
            append_rows(args.out, [row])
            solved[run.key] = row["solved"] in (1, "1")
            print(f"  {run.algo:5} w={run.w:<5} {run.options_label:15} "
                  f"{run.map_path.stem} "
                  f"{run.scen_path.stem} k={run.k}: "
                  f"{'solved' if solved[run.key] else 'unsolved'} "
                  f"{float(row['runtime_s']):.2f}s", flush=True)  # fmt: skip

    level = 0
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        while any(level < len(groups[group]) for group in active):
            pending = [
                run
                for group in sorted(active)
                if level < len(groups[group])
                for run in groups[group][level]
                if run.key not in solved
            ]
            if pending:
                print(f"level {level}: {len(pending)} runs", flush=True)
            try:
                list(pool.map(run_and_record, pending))  # waits for the whole level
            except WorkerError as error:
                print(f"benchmark aborted: {error}", file=sys.stderr)
                return 1

            for group in sorted(active):
                if level >= len(groups[group]):
                    continue
                runs = groups[group][level]
                successes = sum(solved.get(run.key, False) for run in runs)
                if successes == 0:
                    print(f"early stop {group} at k={runs[0].k}: success rate 0")
                    active.discard(group)
            level += 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
