"""Compare our solvers with the reference EECBS binary on the same instances.

Run through ``scripts/crosscheck.sh``, which builds the reference binary first.

For each instance (map, scenario, k):

- w = 1: our CBS and the reference EECBS with ``--suboptimality=1`` are both
  optimal, so their sums of costs must match EXACTLY.
- w = W (default 1.1): our ECBS and the reference EECBS with ``--suboptimality=W``;
  we compare how many instances each solves and check that every SOC is within
  ``W`` times the optimum from the w = 1 runs.

A mismatch means a bug in OUR code (or a convention difference to explain), never a
reason to copy the reference implementation. Rows go to ``results/crosscheck.csv``;
the exit code is 1 if any w = 1 SOC differs or a bound is violated.
"""

import argparse
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from mapf.cbs import CBSSolver  # noqa: E402
from mapf.ecbs import ECBSSolver  # noqa: E402
from mapf.instance import load_instance  # noqa: E402

DEFAULT_INSTANCES = [
    (map_name, scen_id, 10)
    for map_name in ("empty-32-32", "random-32-32-20")
    for scen_id in range(1, 11)
]  # 20 instances our CBS solves well within the timeout


def run_reference(binary: Path, map_path, scen_path, k, w, timeout_s) -> int | None:
    """Reference EECBS sum of costs, or None if it did not solve the instance."""
    with tempfile.TemporaryDirectory() as tmp:
        out_csv = Path(tmp) / "out.csv"
        command = [
            str(binary), "-m", str(map_path), "-a", str(scen_path),
            "-o", str(out_csv), "-k", str(k), "-t", str(timeout_s),
            f"--suboptimality={w}",
        ]  # fmt: skip
        subprocess.run(command, capture_output=True, timeout=timeout_s + 30)
        if not out_csv.exists():
            return None
        with out_csv.open(newline="") as file:
            row = next(csv.DictReader(file))
        cost = int(float(row["solution cost"]))
        return cost if cost >= 0 else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--eecbs", type=Path, required=True, help="reference binary")
    parser.add_argument("--data-dir", type=Path, default=REPO / "data")
    parser.add_argument("--w", type=float, default=1.1)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--out", type=Path, default=REPO / "results" / "crosscheck.csv")
    args = parser.parse_args(argv)

    rows, problems = [], []
    for map_name, scen_id, k in DEFAULT_INSTANCES:
        map_path = args.data_dir / "maps" / f"{map_name}.map"
        scen_path = args.data_dir / "scens" / f"{map_name}-random-{scen_id}.scen"
        if not map_path.exists() or not scen_path.exists():
            sys.exit(f"missing {map_path} or {scen_path}; run download_benchmark.sh")
        instance = load_instance(map_path, scen_path, k)

        ours_opt = CBSSolver(instance).solve(args.timeout).stats
        ours_w = ECBSSolver(instance, args.w).solve(args.timeout).stats
        ref_opt = run_reference(args.eecbs, map_path, scen_path, k, 1, args.timeout)
        ref_w = run_reference(args.eecbs, map_path, scen_path, k, args.w, args.timeout)

        row = {
            "map": map_name, "scen": scen_id, "k": k,
            "ours_cbs_soc": ours_opt.soc if ours_opt.solved else "",
            "ref_w1_soc": ref_opt if ref_opt is not None else "",
            "ours_ecbs_soc": ours_w.soc if ours_w.solved else "",
            "ref_w_soc": ref_w if ref_w is not None else "",
        }  # fmt: skip
        optimum = ours_opt.soc if ours_opt.solved else ref_opt
        if ours_opt.solved and ref_opt is not None and ours_opt.soc != ref_opt:
            problems.append(f"{map_name} scen {scen_id}: w=1 SOC {ours_opt.soc} "
                            f"!= reference {ref_opt}")  # fmt: skip
        for label, soc in (("ours ECBS", row["ours_ecbs_soc"]), ("ref", ref_w)):
            if optimum is not None and soc not in ("", None):
                if soc > args.w * optimum + 1e-9:
                    problems.append(f"{map_name} scen {scen_id}: {label} SOC {soc} "
                                    f"> {args.w} * {optimum}")  # fmt: skip
        rows.append(row)
        print(", ".join(f"{key}={value}" for key, value in row.items()), flush=True)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    def solved(column: str) -> int:
        return sum(row[column] != "" for row in rows)

    matches = sum(
        row["ours_cbs_soc"] != "" and row["ours_cbs_soc"] == row["ref_w1_soc"]
        for row in rows
    )
    print(f"\ninstances: {len(rows)}")
    print(f"w=1   solved: ours CBS {solved('ours_cbs_soc')}, "
          f"reference {solved('ref_w1_soc')}; identical SOC on {matches}")  # fmt: skip
    print(f"w={args.w} solved: ours ECBS {solved('ours_ecbs_soc')}, "
          f"reference EECBS {solved('ref_w_soc')}")  # fmt: skip
    for problem in problems:
        print(f"MISMATCH: {problem}")
    print(f"rows written to {args.out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
