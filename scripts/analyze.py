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
  seed; unsolved = timeout) for CBS vs each ECBS w, ECBS vs each EECBS variant at
  equal w, and plain EECBS vs each EECBS variant with options (the ablation).
- ``search``: search effort per (map, solver, k): median constraint-tree nodes
  generated/expanded and low-level nodes expanded (solved runs only; these are
  language-independent), and median/max peak memory in MB (all runs). Figures
  ``ct_generated_<map>.pdf``, ``ll_expanded_<map>.pdf`` (log y) and
  ``peak_mem_<map>.pdf``.
- ``growth``: least-squares fits of the median runtime against k, per (map,
  solver), over the k where the median is defined (at least 3 points): slope of
  log(runtime) vs log(k) (polynomial degree) and of ln(runtime) vs k (exponential
  rate, reported as the runtime factor per 10 extra agents), each with its R^2.
- ``summary``: per (map, solver): solved out of every (scen, k) instance that any
  solver on that map attempted (levels skipped by early stopping count as
  unsolved), and medians over the instances that EVERY solver on that map solved
  (a fair comparison set): runtime, CT nodes expanded, low-level nodes expanded,
  mean subopt.

A solver is labelled ``cbs`` or ``<algo> w=<w>``.
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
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
    solvers = set(frame["solver"])
    ecbs_ws = sorted(frame.loc[frame["algo"] == "ecbs", "w"].unique())
    comparisons += [("cbs", f"ecbs w={w:g}") for w in ecbs_ws]
    # Every EECBS variant (any options) against ECBS with the same w.
    eecbs = frame.loc[frame["algo"] == "eecbs", ["solver", "w"]].drop_duplicates()
    comparisons += [
        (f"ecbs w={w:g}", solver)
        for solver, w in sorted(zip(eecbs["solver"], eecbs["w"]))
        if w in ecbs_ws
    ]
    # Ablation: every EECBS variant with options against plain EECBS at equal w.
    comparisons += [
        (f"eecbs w={w:g}", solver)
        for solver, w in sorted(zip(eecbs["solver"], eecbs["w"]))
        if solver != f"eecbs w={w:g}" and f"eecbs w={w:g}" in solvers
    ]
    # Skip comparisons with a solver absent from this CSV (e.g. no CBS in ablation).
    comparisons = [(a, b) for a, b in comparisons if a in solvers and b in solvers]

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


def search_table(frame: pd.DataFrame) -> pd.DataFrame:
    keys = ["map", "solver", "k"]
    solved = (
        frame[frame["solved"]]
        .groupby(keys, as_index=False)
        .agg(
            solved=("solved", "size"),
            median_ct_generated=("ct_generated", "median"),
            median_ct_expanded=("ct_expanded", "median"),
            median_ll_expanded=("ll_expanded", "median"),
        )
    )
    memory = frame.assign(peak_mem_mb=frame["peak_mem_kb"] / 1024)
    memory = memory.groupby(keys, as_index=False).agg(
        runs=("solved", "size"),
        median_peak_mem_mb=("peak_mem_mb", "median"),
        max_peak_mem_mb=("peak_mem_mb", "max"),
    )
    table = memory.merge(solved, on=keys, how="left")
    table["solved"] = table["solved"].fillna(0).astype(int)
    return table[["map", "solver", "k", "runs", "solved", "median_ct_generated",
                  "median_ct_expanded", "median_ll_expanded", "median_peak_mem_mb",
                  "max_peak_mem_mb"]]  # fmt: skip


def _fit(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Least-squares slope and R^2 of y = a + b x."""
    slope, intercept = np.polyfit(x, y, 1)
    residual = y - (intercept + slope * x)
    total = ((y - y.mean()) ** 2).sum()
    return float(slope), float(1 - (residual**2).sum() / total) if total else 1.0


GROWTH_COLUMNS = ["map", "solver", "points", "k_min", "k_max", "loglog_slope",
                  "loglog_r2", "factor_per_10_agents", "exp_r2"]  # fmt: skip


def growth_table(runtime: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (map_name, solver), group in runtime.groupby(["map", "solver"]):
        group = group.dropna(subset=["median_s"])
        group = group[group["median_s"] > 0].sort_values("k")
        if len(group) < 3:
            continue
        k = group["k"].to_numpy(dtype=float)
        log_t = np.log(group["median_s"].to_numpy(dtype=float))
        loglog_slope, loglog_r2 = _fit(np.log(k), log_t)
        exp_rate, exp_r2 = _fit(k, log_t)
        rows.append({"map": map_name, "solver": solver, "points": len(group),
                     "k_min": int(k.min()), "k_max": int(k.max()),
                     "loglog_slope": loglog_slope, "loglog_r2": loglog_r2,
                     "factor_per_10_agents": float(np.exp(10 * exp_rate)),
                     "exp_r2": exp_r2})  # fmt: skip
    return pd.DataFrame(rows, columns=GROWTH_COLUMNS)


def summary_table(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for map_name in sorted(frame["map"].unique()):
        on_map = frame[frame["map"] == map_name]
        attempted = on_map[["scen", "k", "seed"]].drop_duplicates()
        solvers = list(on_map["solver"].unique())
        solved_by = on_map[on_map["solved"]].groupby(["scen", "k", "seed"])["solver"]
        common = solved_by.nunique()
        common = common[common == len(solvers)].reset_index()[["scen", "k", "seed"]]
        for solver in solvers:
            runs = on_map[on_map["solver"] == solver]
            shared = runs.merge(common, on=["scen", "k", "seed"])
            subopt = shared["soc"] / shared["lb"].where(shared["lb"] > 0)
            rows.append({"map": map_name, "solver": solver,
                         "instances": len(attempted),
                         "solved": int(runs["solved"].sum()),
                         "success_rate": runs["solved"].sum() / len(attempted),
                         "common_solved": len(shared),
                         "median_runtime_s": shared["runtime_s"].median(),
                         "median_ct_expanded": shared["ct_expanded"].median(),
                         "median_ll_expanded": shared["ll_expanded"].median(),
                         "mean_subopt": subopt.mean()})  # fmt: skip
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
    search = search_table(frame)
    save_table(search, args.out, "search", "Search effort and peak memory")
    save_table(growth_table(runtime), args.out, "growth",
               "Fits of median runtime against k")  # fmt: skip
    summary = summary_table(frame)
    save_table(summary, args.out, "summary", "Per-solver summary")

    plot_by_k(success, "success_rate", styles, args.out, "success", "success rate")
    plot_by_k(runtime, "median_s", styles, args.out, "runtime", "runtime (s)",
              log_y=True)  # fmt: skip
    plot_by_k(runtime, "median_s", styles, args.out, "runtime_loglog", "runtime (s)",
              log_y=True, log_x=True)  # fmt: skip
    plot_by_k(search, "median_ct_generated", styles, args.out, "ct_generated",
              "CT nodes generated (median, solved)", log_y=True)  # fmt: skip
    plot_by_k(search, "median_ll_expanded", styles, args.out, "ll_expanded",
              "low-level nodes expanded (median, solved)", log_y=True)  # fmt: skip
    plot_by_k(search, "median_peak_mem_mb", styles, args.out, "peak_mem",
              "peak memory (MB, median)")  # fmt: skip

    with pd.option_context("display.width", 120, "display.max_columns", 20):
        print(success.to_string(index=False))
        print()
        print(tests.to_string(index=False))
        print()
        print(summary.to_string(index=False))
    print(f"\ntables in {args.out / 'tables'}, figures in {args.out / 'figures'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
