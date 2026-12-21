"""Profile solvers with cProfile and report where the time goes.

Usage::

    uv run python -O scripts/profile_solver.py --config scripts/configs/profile.json \\
        --out results/profile

Config (JSON)::

    {
      "data_dir": "data",
      "timeout_s": 120,
      "cases": [{"name": "cbs-random-k20", "map": "random-32-32-20",
                 "scen": "random-32-32-20-random-1.scen", "agents": 20,
                 "algo": "cbs"},
                {"name": "eecbs-wdg", ..., "algo": "eecbs", "w": 1.05,
                 "options": ["wdg"]}]
    }

For every case this writes, into ``--out``:

- ``<name>.prof``: raw cProfile data (open with ``python -m pstats`` or snakeviz);
- ``<name>.txt``: solver statistics plus the top functions by own time and by
  cumulative time.

and two tables over all cases, one column per source file of ``mapf``:

- ``components_own.csv``: share of total time spent *inside* the file's own
  functions (exclusive time). C built-ins (heapq, set/dict methods, ...) are
  ``builtins``; other Python code outside ``src/mapf`` is ``stdlib``.
- ``components_inclusive.csv``: share of total time spent in the file's functions
  *including* everything they call (largest cumulative time of any function in
  the file). Shares of different files overlap and need not sum to 1. Example:
  with the WDG heuristic, EECBS runs a 2-agent CBS per conflicting pair, so
  ``cbs.py`` gets a large inclusive share in an EECBS run: that is the WDG cost
  (``wdg.py`` itself only holds the cheap vertex-cover step).

Run with ``-O``: the solvers' validator asserts (``if __debug__``) would otherwise
show up as a component of their own. Profiling roughly doubles the runtime, so the
absolute times are not comparable with the benchmark; the shares are what matter.
"""

import argparse
import cProfile
import csv
import io
import json
import pstats
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from mapf.cbs import CBSSolver  # noqa: E402
from mapf.ecbs import ECBSSolver  # noqa: E402
from mapf.eecbs import EECBSOptions, EECBSSolver  # noqa: E402
from mapf.instance import load_instance  # noqa: E402

TOP_FUNCTIONS = 15


def build_solver(case: dict, instance):
    algo = case["algo"]
    if algo == "cbs":
        return CBSSolver(instance)
    w = float(case.get("w", 1.1))
    if algo == "ecbs":
        return ECBSSolver(instance, w)
    if algo == "eecbs":
        options = set(case.get("options", ()))
        unknown = options - {"pc", "bypass", "wdg"}
        if unknown:
            sys.exit(f"{case['name']}: unknown options {sorted(unknown)}")
        return EECBSSolver(
            instance,
            w,
            EECBSOptions("pc" in options, "bypass" in options, "wdg" in options),
        )
    sys.exit(f"{case['name']}: unknown algo {algo!r}")


def component_of(filename: str) -> str:
    """Source file inside the mapf package, e.g. ``low_level_focal.py``."""
    if filename == "~":  # cProfile's file name for C functions
        return "builtins"
    path = Path(filename)
    if path.parent.name == "mapf" and path.suffix == ".py":
        return path.name
    return "stdlib"


def component_shares(stats: pstats.Stats) -> tuple[dict, dict]:
    """(own, inclusive) time per component as fractions of the total run time."""
    own_time: dict[str, float] = defaultdict(float)
    inclusive: dict[str, float] = defaultdict(float)
    # stats.stats: (file, line, function) -> (calls, prim calls, tottime, cumtime, ..)
    for (filename, _, _), (_, _, tottime, cumtime, _) in stats.stats.items():
        component = component_of(filename)
        own_time[component] += tottime
        # Max, not sum: a caller's cumulative time already contains its callees'
        # time in the same file, so summing would count it twice.
        inclusive[component] = max(inclusive[component], cumtime)
    total = sum(own_time.values()) or 1.0
    return (
        {name: seconds / total for name, seconds in own_time.items()},
        {name: min(seconds / total, 1.0) for name, seconds in inclusive.items()},
    )


def profile_case(case: dict, data_dir: Path, timeout_s: float, out: Path) -> dict:
    map_path = data_dir / "maps" / f"{case['map']}.map"
    scen_path = data_dir / "scens" / case["scen"]
    instance = load_instance(str(map_path), str(scen_path), int(case["agents"]))
    solver = build_solver(case, instance)

    profiler = cProfile.Profile()
    profiler.enable()
    result = solver.solve(timeout_s)
    profiler.disable()
    profiler.dump_stats(out / f"{case['name']}.prof")

    s = result.stats
    summary = (
        f"case: {case['name']}\n"
        f"instance: {case['map']} {case['scen']} k={case['agents']}\n"
        f"solver: {case['algo']} w={case.get('w', '')} "
        f"options={'+'.join(case.get('options', ())) or '-'}\n"
        f"solved={int(s.solved)} runtime_s(profiled)={s.runtime_s:.2f} "
        f"soc={s.soc} lb={s.lb} ct_generated={s.ct_generated} "
        f"ct_expanded={s.ct_expanded} ll_expanded={s.ll_expanded}\n"
    )
    stream = io.StringIO()
    stats = pstats.Stats(profiler, stream=stream).strip_dirs()
    stream.write("\n== top functions by own time ==\n")
    stats.sort_stats("tottime").print_stats(TOP_FUNCTIONS)
    stream.write("\n== top functions by cumulative time ==\n")
    stats.sort_stats("cumulative").print_stats(TOP_FUNCTIONS)
    (out / f"{case['name']}.txt").write_text(summary + stream.getvalue())

    # Shares need the full paths, so use a fresh (unstripped) Stats object.
    own, inclusive = component_shares(pstats.Stats(profiler))
    print(summary.rstrip())
    print("    own time / inclusive time:")
    for name, share in sorted(own.items(), key=lambda item: -item[1])[:6]:
        print(f"    {share:6.1%} / {inclusive[name]:6.1%}  {name}")
    return {"case": case["name"], "solved": int(s.solved), "own": own,
            "inclusive": inclusive}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Profile MAPF solvers (cProfile).")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="output directory")
    parser.add_argument("--data-dir", type=Path, help="default: config data_dir")
    args = parser.parse_args(argv)

    config = json.loads(args.config.read_text())
    data_dir = args.data_dir or REPO / config.get("data_dir", "data")
    timeout_s = float(config.get("timeout_s", 120))
    args.out.mkdir(parents=True, exist_ok=True)
    if __debug__:
        print("note: run with python -O so validator asserts are not profiled")

    rows = [
        profile_case(case, data_dir, timeout_s, args.out) for case in config["cases"]
    ]

    for kind in ("own", "inclusive"):
        components = sorted({name for row in rows for name in row[kind]})
        with (args.out / f"components_{kind}.csv").open("w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["case", "solved", *components])
            for row in rows:
                writer.writerow(
                    [row["case"], row["solved"]]
                    + [f"{row[kind].get(name, 0.0):.4f}" for name in components]
                )
    print(f"profiles and components_{{own,inclusive}}.csv in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
