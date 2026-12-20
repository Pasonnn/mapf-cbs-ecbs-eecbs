"""Turn benchmark CSV rows into tables (CSV + LaTeX) and figures (PDF).

Usage::

    uv run --with pandas --with scipy --extra visual python scripts/analyze.py \\
        results/benchmark.csv [--out results]

Outputs (``<out>/tables/*.csv|.tex``, ``<out>/figures/*.pdf``):

- ``success``: success rate per (map, solver, k); figure ``success_<map>.pdf``.
- ``runtime``: median and IQR runtime per (map, solver, k); figures
  ``runtime_<map>.pdf`` (log y) and ``runtime_loglog_<map>.pdf`` (log-log).
  Unsolved runs count as ``timeout_s`` (right-censored), so a median is defined
  whenever at least half of the runs are solved; it is shown only then.
- ``quality``: mean/max SOC and ``subopt = soc / lb`` per (map, solver, k), solved
  runs only.
- ``gap_vs_cbs``: ECBS/EECBS SOC relative to CBS on instances BOTH solved
  (``soc / soc_cbs - 1``; CBS is optimal).
- ``wilcoxon``: Wilcoxon signed-rank test on paired runtimes (same map, scen, k,
  seed; unsolved = timeout) for CBS vs each ECBS w and ECBS vs EECBS at equal w.

A solver is labelled ``cbs`` or ``<algo> w=<w>``.
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import wilcoxon  # noqa: E402

INSTANCE = ["map", "scen", "k", "seed"]
# Categorical slots in fixed order (validated default palette of the dataviz
# guide), each paired with its own marker so identity never relies on color alone.
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
SERIES_MARKERS = ["o", "s", "^", "D", "v", "P"]
INK, MUTED, GRID = "#1f1f1e", "#6b6a63", "#e4e3de"


def load(paths: list[Path]) -> pd.DataFrame:
    frame = pd.concat([pd.read_csv(path) for path in paths], ignore_index=True)
    if "options" not in frame:
        frame["options"] = ""  # CSV files written before EECBS options existed
    frame["options"] = frame["options"].astype("string").fillna("")
    frame = frame.drop_duplicates(
        subset=[*INSTANCE, "algo", "w", "options"], keep="last"
    )
    frame["solver"] = [
        "cbs"
        if algo == "cbs"
        else f"{algo} w={w:g}" + (f" [{options}]" if options else "")
        for algo, w, options in zip(frame["algo"], frame["w"], frame["options"])
    ]
    frame["solved"] = frame["solved"].astype(bool)
    # Censored runtime: an unsolved run took (at least) the whole timeout.
    frame["runtime_censored"] = frame["runtime_s"].where(
        frame["solved"], frame["timeout_s"]
    )
    return frame


def solver_order(frame: pd.DataFrame) -> list[str]:
    """cbs first, then each algorithm by increasing w: a fixed entity order."""
    keys = frame[["solver", "algo", "w", "options"]].drop_duplicates()
    keys = keys.assign(is_cbs=keys["algo"] != "cbs").sort_values(
        ["is_cbs", "algo", "w", "options"]
    )
    return list(keys["solver"])


def style_for(solvers: list[str]) -> dict[str, tuple[str, str]]:
    if len(solvers) > len(SERIES_COLORS):
        raise SystemExit("more than 6 solvers: split the analysis into several runs")
    return {
        solver: (SERIES_COLORS[i], SERIES_MARKERS[i])
        for i, solver in enumerate(solvers)
    }


def save_table(table: pd.DataFrame, out: Path, name: str, caption: str) -> None:
    table.to_csv(out / "tables" / f"{name}.csv", index=False)
    (out / "tables" / f"{name}.tex").write_text(to_latex(table, caption, name))


def to_latex(table: pd.DataFrame, caption: str, label: str) -> str:
    """Minimal booktabs table (avoids pandas' optional jinja2 dependency)."""

    def cell(value) -> str:
        if isinstance(value, float):
            text = "--" if pd.isna(value) else f"{value:.3g}"
        else:
            text = str(value)
        return text.replace("_", r"\_").replace("%", r"\%")

    columns = " & ".join(cell(column) for column in table.columns)
    rows = [
        " & ".join(cell(v) for v in row) + r" \\" for row in table.itertuples(False)
    ]
    return "\n".join(
        [
            r"\begin{table}[ht]",
            r"\centering",
            rf"\caption{{{caption}}}",
            rf"\label{{tab:{label}}}",
            rf"\begin{{tabular}}{{{'l' * len(table.columns)}}}",
            r"\toprule",
            columns + r" \\",
            r"\midrule",
            *rows,
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table}",
            "",
        ]
    )


def new_axes(title: str, ylabel: str):
    figure, axes = plt.subplots(figsize=(6.4, 4.0))
    axes.set_title(title, loc="left", color=INK, fontsize=11)
    axes.set_xlabel("number of agents k", color=MUTED)
    axes.set_ylabel(ylabel, color=MUTED)
    axes.grid(True, color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axes.spines[side].set_color(GRID)
    axes.tick_params(colors=MUTED)
    return figure, axes


def finish(figure, axes, path: Path) -> None:
    axes.legend(frameon=False, labelcolor=INK)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)


def success_table(frame: pd.DataFrame) -> pd.DataFrame:
    table = frame.groupby(["map", "solver", "k"], as_index=False).agg(
        runs=("solved", "size"), solved=("solved", "sum")
    )
    table["success_rate"] = table["solved"] / table["runs"]
    return table


def runtime_table(frame: pd.DataFrame) -> pd.DataFrame:
    grouped = frame.groupby(["map", "solver", "k"])["runtime_censored"]
    table = grouped.quantile([0.25, 0.5, 0.75]).unstack().reset_index()
    table.columns = ["map", "solver", "k", "q1_s", "median_s", "q3_s"]
    success = success_table(frame)[["map", "solver", "k", "success_rate"]]
    table = table.merge(success, on=["map", "solver", "k"])
    # The censored median is only meaningful when >= half of the runs are solved.
    table.loc[table["success_rate"] < 0.5, ["q1_s", "median_s", "q3_s"]] = float("nan")
    return table.drop(columns="success_rate")


def quality_table(frame: pd.DataFrame) -> pd.DataFrame:
    solved = frame[frame["solved"]].copy()
    solved["subopt"] = solved["soc"] / solved["lb"].where(solved["lb"] > 0)
    return solved.groupby(["map", "solver", "k"], as_index=False).agg(
        solved=("soc", "size"),
        mean_soc=("soc", "mean"),
        mean_subopt=("subopt", "mean"),
        max_subopt=("subopt", "max"),
    )


def gap_table(frame: pd.DataFrame) -> pd.DataFrame:
    cbs = frame[(frame["algo"] == "cbs") & frame["solved"]]
    others = frame[(frame["algo"] != "cbs") & frame["solved"]]
    paired = others.merge(cbs[[*INSTANCE, "soc"]], on=INSTANCE, suffixes=("", "_cbs"))
    if paired.empty:
        return pd.DataFrame(columns=["map", "solver", "pairs", "mean_gap", "max_gap"])
    paired["gap"] = paired["soc"] / paired["soc_cbs"] - 1
    return paired.groupby(["map", "solver"], as_index=False).agg(
        pairs=("gap", "size"), mean_gap=("gap", "mean"), max_gap=("gap", "max")
    )


def wilcoxon_table(frame: pd.DataFrame) -> pd.DataFrame:
    comparisons = []
    ecbs_ws = sorted(frame.loc[frame["algo"] == "ecbs", "w"].unique())
    comparisons += [("cbs", f"ecbs w={w:g}") for w in ecbs_ws]
    # Every EECBS variant (any options) against ECBS with the same w.
    eecbs = frame.loc[frame["algo"] == "eecbs", ["solver", "w"]].drop_duplicates()
    comparisons += [
        (f"ecbs w={w:g}", solver)
        for solver, w in sorted(zip(eecbs["solver"], eecbs["w"]))
        if w in ecbs_ws
    ]

    rows = []
    for map_name in sorted(frame["map"].unique()):
        on_map = frame[frame["map"] == map_name]
        for first, second in comparisons:
            a = on_map[on_map["solver"] == first][[*INSTANCE, "runtime_censored"]]
            b = on_map[on_map["solver"] == second][[*INSTANCE, "runtime_censored"]]
            paired = a.merge(b, on=INSTANCE, suffixes=("_a", "_b"))
            diff = paired["runtime_censored_a"] - paired["runtime_censored_b"]
            row = {"map": map_name, "a": first, "b": second, "pairs": len(paired),
                   "median_diff_s": diff.median() if len(diff) else float("nan"),
                   "statistic": float("nan"), "p_value": float("nan")}  # fmt: skip
            if (diff != 0).sum() >= 1:
                test = wilcoxon(
                    paired["runtime_censored_a"], paired["runtime_censored_b"]
                )
                row.update(statistic=test.statistic, p_value=test.pvalue)
            rows.append(row)
    return pd.DataFrame(rows)


def plot_by_k(table, column, styles, out, prefix, ylabel, log_y=False, log_x=False):
    for map_name in sorted(table["map"].unique()):
        on_map = table[table["map"] == map_name]
        figure, axes = new_axes(f"{ylabel} - {map_name}", ylabel)
        for solver, (color, marker) in styles.items():
            series = on_map[on_map["solver"] == solver].sort_values("k")
            if series.empty or series[column].isna().all():
                continue
            axes.plot(series["k"], series[column], color=color, marker=marker,
                      markersize=5, linewidth=2, label=solver)  # fmt: skip
            if column == "median_s":
                axes.fill_between(series["k"], series["q1_s"], series["q3_s"],
                                  color=color, alpha=0.15, linewidth=0)  # fmt: skip
        if log_y:
            axes.set_yscale("log")
        if log_x:
            axes.set_xscale("log")
        if column == "success_rate":
            axes.set_ylim(-0.02, 1.02)
        finish(figure, axes, out / "figures" / f"{prefix}_{map_name}.pdf")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze MAPF benchmark CSV files.")
    parser.add_argument("csv", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    (args.out / "tables").mkdir(parents=True, exist_ok=True)
    (args.out / "figures").mkdir(parents=True, exist_ok=True)

    frame = load(args.csv)
    frame["map"] = frame["map"].str.removesuffix(".map")
    styles = style_for(solver_order(frame))

    success = success_table(frame)
    runtime = runtime_table(frame)
    save_table(success, args.out, "success", "Success rate by number of agents")
    save_table(runtime, args.out, "runtime", "Runtime (s), median and IQR")
    save_table(quality_table(frame), args.out, "quality", "Solution quality")
    save_table(gap_table(frame), args.out, "gap_vs_cbs", "SOC gap relative to CBS")
    tests = wilcoxon_table(frame)
    save_table(tests, args.out, "wilcoxon", "Wilcoxon signed-rank on runtime")

    plot_by_k(success, "success_rate", styles, args.out, "success", "success rate")
    plot_by_k(runtime, "median_s", styles, args.out, "runtime", "runtime (s)",
              log_y=True)  # fmt: skip
    plot_by_k(runtime, "median_s", styles, args.out, "runtime_loglog", "runtime (s)",
              log_y=True, log_x=True)  # fmt: skip

    with pd.option_context("display.width", 120, "display.max_columns", 20):
        print(success.to_string(index=False))
        print()
        print(tests.to_string(index=False))
    print(f"\ntables in {args.out / 'tables'}, figures in {args.out / 'figures'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
