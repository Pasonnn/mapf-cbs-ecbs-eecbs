"""Command-line solver: run one instance and append one CSV row.

Usage::

    python -m mapf.cli --map M --scen S --agents K --algo {cbs,ecbs,eecbs} \\
        --w 1.1 --timeout 60 --seed 0 --out result.csv [--paths paths.json] \\
        [--prioritize-conflicts] [--bypass] [--wdg]      # EECBS options

Each successful run (valid arguments, loadable instance) appends EXACTLY ONE row.
Unsolved runs (timeout or unsolvable) have ``solved=0`` and empty cost fields.
Argument or input errors print to stderr, write no row, and exit with code 2.
"""

import argparse
import csv
import json
import math
import subprocess
import sys
from pathlib import Path

from mapf.cbs import CBSSolver
from mapf.ecbs import ECBSSolver
from mapf.eecbs import EECBSOptions, EECBSSolver
from mapf.grid import MapFormatError
from mapf.instance import Instance, ScenarioFormatError, load_instance
from mapf.stats import SolverResult

CSV_COLUMNS = [
    "map", "scen", "k", "algo", "w", "solved", "runtime_s", "soc", "lb", "subopt",
    "ct_generated", "ct_expanded", "ll_expanded", "peak_mem_kb", "seed",
    # Extra columns required by README/AGENTS.md for reproducible results:
    "makespan", "timeout_s", "commit",
    "options",  # EECBS enhancements, e.g. "pc+bypass+wdg"; empty otherwise
]  # fmt: skip


def current_commit() -> str:
    """Short commit hash of this repository, ``-dirty`` if modified; else unknown."""
    repo = Path(__file__).resolve().parents[2]
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=repo, capture_output=True, text=True, check=True,
        ).stdout.strip()  # fmt: skip
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=repo, capture_output=True, text=True, check=True,
        ).stdout.strip()  # fmt: skip
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{commit}-dirty" if dirty else commit


def csv_row(
    args: argparse.Namespace, w: float, result: SolverResult, options: str = ""
) -> dict:
    stats = result.stats
    row = {
        "map": Path(args.map).name,
        "scen": Path(args.scen).name,
        "k": args.agents,
        "algo": args.algo,
        "w": w,
        "solved": int(stats.solved),
        "runtime_s": f"{stats.runtime_s:.6f}",
        "soc": "",
        "lb": "",
        "subopt": "",
        "ct_generated": stats.ct_generated,
        "ct_expanded": stats.ct_expanded,
        "ll_expanded": stats.ll_expanded,
        "peak_mem_kb": stats.peak_mem_kb,
        "seed": args.seed,
        "makespan": "",
        "timeout_s": args.timeout,
        "commit": current_commit(),
        "options": options,
    }
    if stats.solved:
        # lb == 0 only when every agent starts at its goal, so soc == lb == 0.
        subopt = stats.soc / stats.lb if stats.lb > 0 else 1.0
        row.update(
            soc=stats.soc, lb=stats.lb, subopt=f"{subopt:.6f}", makespan=stats.makespan
        )
    return row


def append_csv_row(out_path: Path, row: dict) -> None:
    write_header = not out_path.exists() or out_path.stat().st_size == 0
    with out_path.open("a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


def write_paths(path_file: Path, instance: Instance, result: SolverResult) -> None:
    """Write paths as JSON ``(row, column)`` lists, ready for mapf.visualization."""
    grid = instance.grid
    obstacles = [
        grid.position(cell)
        for cell in range(grid.num_cells)
        if not grid.is_passable(cell)
    ]
    data = {
        "shape": [grid.height, grid.width],
        "obstacles": obstacles,
        "paths": [[grid.position(cell) for cell in path] for path in result.paths],
    }
    path_file.write_text(json.dumps(data))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mapf-solve", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--map", required=True, help="MovingAI .map file")
    parser.add_argument("--scen", required=True, help="MovingAI .scen file")
    parser.add_argument("--agents", type=int, required=True, help="first K agents")
    parser.add_argument("--algo", required=True, choices=["cbs", "ecbs", "eecbs"])
    parser.add_argument("--w", type=float, default=1.1, help="suboptimality bound")
    parser.add_argument("--timeout", type=float, default=60.0, help="seconds")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", required=True, type=Path, help="CSV file to append")
    parser.add_argument("--paths", type=Path, help="optional JSON file for paths")
    eecbs = parser.add_argument_group("EECBS enhancements (ablation switches)")
    eecbs.add_argument(
        "--prioritize-conflicts",
        action="store_true",
        help="cardinal > semi-cardinal > non-cardinal (MDD)",
    )
    eecbs.add_argument("--bypass", action="store_true", help="adopt bypass paths")
    eecbs.add_argument("--wdg", action="store_true", help="WDG heuristic")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    options = EECBSOptions(args.prioritize_conflicts, args.bypass, args.wdg)
    if options.label and args.algo != "eecbs":
        print(
            "--prioritize-conflicts/--bypass/--wdg need --algo eecbs", file=sys.stderr
        )
        return 2
    if not math.isfinite(args.w) or args.w < 1.0:
        print("--w must be >= 1 and finite", file=sys.stderr)
        return 2
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        print("--timeout must be positive and finite", file=sys.stderr)
        return 2
    # CBS is optimal and ignores --w; record 1 to avoid misleading rows.
    w = 1.0 if args.algo == "cbs" else args.w

    try:
        instance = load_instance(args.map, args.scen, args.agents)
    except (OSError, ValueError, MapFormatError, ScenarioFormatError) as error:
        print(f"cannot load instance: {error}", file=sys.stderr)
        return 2

    if args.algo == "cbs":
        solver = CBSSolver(instance)
    elif args.algo == "ecbs":
        solver = ECBSSolver(instance, w)
    else:
        solver = EECBSSolver(instance, w, options)
    result = solver.solve(args.timeout)
    row = csv_row(args, w, result, options.label)
    append_csv_row(args.out, row)
    print(",".join(str(row[column]) for column in CSV_COLUMNS))
    if result.stats.solved and args.paths is not None:
        write_paths(args.paths, instance, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
