"""Print LaTeX table rows and plot series from the full run and WDG ablation."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import median, quantiles

from scipy.stats import wilcoxon

MAPS = (
    ("empty-32-32", "Empty"),
    ("random-32-32-20", "Random"),
    ("den312d", "Dungeon"),
    ("warehouse-10-20-10-2-1", "Warehouse"),
)
WEIGHTS = (1.0, 1.01, 1.05, 1.10, 1.20)
PLOTS = (
    (1.0, "deepblue,mark=square*", "CBS"),
    (1.01, "burntorange,densely dashed,mark=triangle*", "ECBS $w=1.01$"),
    (1.20, "deepteal,dashdotted,mark=*", "ECBS $w=1.20$"),
)


def load(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def case(row):
    return row["map"], row["scen"], row["k"], row["seed"]


def solved(rows):
    return [row for row in rows if row["solved"] == "1"]


def elapsed(row):
    return float(row["runtime_s"] if row["solved"] == "1" else row["timeout_s"])


def latex(name, value):
    print(rf"\def\{name}{{{value}}}")


def latex_block(name, lines):
    print(rf"\def\{name}{{%")
    print("\n".join(f"  {line}" for line in lines))
    print("}")


def table_row(*cells):
    return " & ".join(map(str, cells)) + r" \\"


def paired_timing(name, first, second):
    a = {case(row): elapsed(row) for row in first}
    b = {case(row): elapsed(row) for row in second}
    assert len(a) == len(first) == len(b) == len(second) and a.keys() == b.keys()
    delta = [round(a[key] - b[key], 6) for key in sorted(a)]
    latex(name + "Ms", f"{median(delta) * 1000:.1f}")
    mantissa, exponent = f"{wilcoxon(delta).pvalue:.2e}".split("e")
    latex(name + "P", rf"{mantissa}\times10^{{{int(exponent)}}}")


def benchmark(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["map"], float(row["w"]), int(row["k"])].append(row)

    lines = []
    for map_name, _ in MAPS:
        level = [groups[map_name + ".map", w, 30] for w in WEIGHTS]
        assert all(
            len(rows) == len({case(row) for row in rows}) == 25 for rows in level
        )
        rates = [100 * len(solved(rows)) // len(rows) for rows in level]
        rss = [median(int(r["peak_mem_kb"]) / 1024 for r in level[i]) for i in (0, -1)]
        lines.append(
            table_row(rf"\texttt{{{map_name}}}", *rates, *(f"{m:.1f}" for m in rss))
        )
    latex_block("BenchmarkRows", lines)

    lines = []
    for map_name, _ in MAPS:
        batches = [groups[map_name + ".map", w, 20] for w in (1.0, 1.20)]
        cbs, ecbs = ({case(r): r for r in solved(batch)} for batch in batches)
        pairs = cbs.keys() & ecbs.keys()
        times = [median(map(elapsed, batch)) * 1000 for batch in batches]
        quality = [
            [median(int(runs[p][metric]) for p in pairs) for runs in (cbs, ecbs)]
            for metric in ("soc", "makespan")
        ]
        lines.append(
            table_row(
                rf"\texttt{{{map_name}}}",
                len(pairs),
                *(f"{t:.1f}" for t in times),
                *(f"{v:g}" for values in quality for v in values),
            )
        )
    latex_block("MatchedRows", lines)

    optimum = {case(r): int(r["soc"]) for r in solved(rows) if r["algo"] == "cbs"}
    example = ("random-32-32-20.map", "random-32-32-20-random-14.scen", "20", "0")
    lines = []
    for w in WEIGHTS[1:]:
        candidates = [r for r in solved(rows) if float(r["w"]) == w]
        gaps = []
        for r in candidates:
            soc, lb = int(r["soc"]), int(r["lb"])
            assert lb <= soc <= w * lb + 1e-9
            if case(r) in optimum:
                opt = optimum[case(r)]
                assert lb <= opt <= soc <= w * opt + 1e-9
                gaps.append(100 * (soc / opt - 1))
        max_ratio = max(
            int(r["soc"]) / int(r["lb"]) for r in candidates if int(r["lb"])
        )
        (task,) = (r for r in candidates if case(r) == example)
        lines.append(
            table_row(
                f"{w:.2f}",
                len(gaps),
                rf"{sum(gaps) / len(gaps):.3f}\%",
                rf"{max(gaps):.3f}\%",
                f"{max_ratio:.3f}",
                *(task[k] for k in ("soc", "makespan", "ct_expanded")),
            )
        )
    latex_block("CostRows", lines)

    for map_name, short in MAPS:
        for metric in (
            ("Success", "Runtime") if short in ("Empty", "Random") else ("Success",)
        ):
            lines = []
            for w, style, label in PLOTS:
                points = []
                for (name, weight, k), batch in sorted(groups.items()):
                    if name != map_name + ".map" or weight != w:
                        continue
                    count = len(solved(batch))
                    if metric == "Success":
                        points.append(f"({k},{100 * count / len(batch):g})")
                    elif 2 * count >= len(batch):
                        points.append(f"({k},{median(map(elapsed, batch)):.6f})")
                lines.append(
                    rf"\addplot[{style}] coordinates {{" + " ".join(points) + "};"
                )
                if metric == "Runtime" and short == "Empty":
                    lines.append(rf"\addlegendentry{{{label}}}")
            latex_block(short + metric, lines)

    paired_timing(
        "BenchmarkPair", groups[example[0], 1.0, 20], groups[example[0], 1.2, 20]
    )


def ablation(rows):
    lines = []
    for label, options in (
        ("ECBS", ""),
        ("EECBS, WDG off", "pc+bypass"),
        ("EECBS, WDG on", "pc+bypass+wdg"),
    ):
        batch = [r for r in rows if r["options"] == options]
        successes = solved(batch)
        assert len(batch) == len({case(r) for r in batch}) == 25
        assert all(
            int(r["lb"]) <= int(r["soc"]) <= 1.05 * int(r["lb"]) + 1e-9
            for r in successes
        )
        q1, center, q3 = quantiles(list(map(elapsed, batch)), n=4, method="inclusive")
        runtime = f"{1000 * center:.1f} [{1000 * q1:.1f}, {1000 * q3:.1f}]"
        lines.append(
            table_row(
                label,
                f"{len(successes)}/{len(batch)}",
                runtime,
                median(int(r["ct_expanded"]) for r in successes),
                median(int(r["soc"]) for r in successes),
            )
        )
    latex_block("AblationRows", lines)
    on = [r for r in rows if r["options"] == "pc+bypass+wdg"]
    off = [r for r in rows if r["options"] == "pc+bypass"]
    paired_timing("WdgPair", on, off)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark_csv", type=Path)
    parser.add_argument("ablation_csv", type=Path)
    args = parser.parse_args()
    print(
        "% Selected aggregates generated by report/evidence.py. See report/README.md."
    )
    benchmark(load(args.benchmark_csv))
    ablation(load(args.ablation_csv))


if __name__ == "__main__":
    main()
