"""Benchmark harness: early stop, resume, peak memory, and the analysis outputs."""

import csv
import json
import shutil
import sys
from pathlib import Path

import pytest
from helpers import data_path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_benchmark  # noqa: E402

# corridor_5x1: agent 1 alone is solvable; agents 1+2 must swap in a corridor
# without a niche, which is unsolvable (CBS/ECBS only stop by timeout).
SWAP_SCEN = (
    "version 1\n"
    "0\tcorridor.map\t5\t1\t0\t0\t4\t0\t4\n"
    "0\tcorridor.map\t5\t1\t4\t0\t0\t0\t4\n"
    "0\tcorridor.map\t5\t1\t2\t0\t2\t0\t0\n"
)


@pytest.fixture
def bench(tmp_path: Path):
    data = tmp_path / "data"
    (data / "maps").mkdir(parents=True)
    (data / "scens").mkdir()
    shutil.copy(data_path("corridor_5x1.map"), data / "maps" / "corridor.map")
    for scen_id in (1, 2):
        (data / "scens" / f"corridor-random-{scen_id}.scen").write_text(SWAP_SCEN)
    config = {
        "timeout_s": 0.3,
        "jobs": 2,
        "solvers": [{"algo": "cbs"}, {"algo": "ecbs", "w": 1.1}],
        "maps": [{"name": "corridor", "scen_ids": [1, 2], "agents": [1, 2, 3]}],
    }
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config))
    out = tmp_path / "results" / "bench.csv"
    argv = ["--config", str(config_path), "--out", str(out), "--data-dir", str(data)]
    return argv, out


def read_rows(out: Path) -> list[dict]:
    with out.open(newline="") as file:
        return list(csv.DictReader(file))


def test_early_stop_resume_and_memory(bench, capsys) -> None:
    argv, out = bench
    assert run_benchmark.main(argv) == 0
    rows = read_rows(out)
    # 2 solvers x 2 scens x (k=1 solved, k=2 unsolved); k=3 skipped by early stop.
    assert len(rows) == 8
    assert {(row["k"], row["solved"]) for row in rows} == {("1", "1"), ("2", "0")}
    assert {row["algo"] for row in rows} == {"cbs", "ecbs"}
    assert all(int(row["peak_mem_kb"]) > 0 for row in rows)
    receipt = out.with_name(out.name + ".env.txt")
    original = out.read_bytes(), receipt.read_bytes()
    assert original[1].startswith(b"date_utc:")

    assert run_benchmark.main(argv) == 0  # resume: nothing left to run
    assert (out.read_bytes(), receipt.read_bytes()) == original

    separate = out.with_name("separate.csv")
    assert run_benchmark.main([*argv, "--out", str(separate), "--jobs", "1"]) == 0
    separate_receipt = separate.with_name("separate.csv.env.txt")
    assert b"parallel_jobs: 1\n" in separate_receipt.read_bytes()
    assert (out.read_bytes(), receipt.read_bytes()) == original

    config_path = Path(argv[1])
    config = json.loads(config_path.read_text())
    config["timeout_s"] = 0.6
    config_path.write_text(json.dumps(config))
    with pytest.raises(SystemExit) as error:
        run_benchmark.main(argv)
    assert error.value.code == 2
    assert "cannot resume" in capsys.readouterr().err
    assert (out.read_bytes(), receipt.read_bytes()) == original


@pytest.mark.parametrize("bad_scenario", [None, "not a MovingAI scenario\n"])
def test_scenario_error_can_resume(bench, capsys, bad_scenario) -> None:
    argv, out = bench
    config_path = Path(argv[1])
    config = json.loads(config_path.read_text())
    config["maps"][0]["agents"] = [1]
    config["solvers"] = [{"algo": "cbs"}]
    config_path.write_text(json.dumps(config))
    scenario = Path(argv[-1]) / "scens" / "corridor-random-2.scen"
    if bad_scenario is None:
        scenario.unlink()
    else:
        scenario.write_text(bad_scenario)

    assert run_benchmark.main([*argv, "--jobs", "1"]) == 1
    captured = capsys.readouterr()
    assert "cannot load instance" in captured.err
    assert "early stop" not in captured.out
    completed = read_rows(out)
    assert len(completed) == 1 and completed[0]["solved"] == "1"

    scenario.write_text(SWAP_SCEN)
    assert run_benchmark.main([*argv, "--jobs", "1"]) == 0
    rows = read_rows(out)
    assert rows[:1] == completed
    assert [row["solved"] for row in rows] == ["1", "1"]
    assert len({row["scen"] for row in rows}) == 2


@pytest.mark.parametrize(
    ("code", "watchdog"),
    [
        ("import time; time.sleep(30)", True),
        ("raise SystemExit(1)", False),
        ("pass", False),
    ],
)
def test_worker_exit(bench, capsys, monkeypatch, code, watchdog) -> None:
    argv, _ = bench
    data = Path(argv[-1])
    run = run_benchmark.Run(
        data / "maps" / "corridor.map",
        data / "scens" / "corridor-random-1.scen",
        1,
        "cbs",
        1.0,
        0,
    )
    popen = run_benchmark.subprocess.Popen
    monkeypatch.setattr(run_benchmark, "KILL_GRACE_S", 0.0)
    monkeypatch.setattr(
        run_benchmark.subprocess,
        "Popen",
        lambda command, **kwargs: popen([command[0], "-c", code], **kwargs),
    )

    if not watchdog:
        with pytest.raises(run_benchmark.WorkerError, match="without a usable result"):
            run_benchmark.execute(run, 1)
        return

    row = run_benchmark.execute(run, 0.1)
    assert row["solved"] == 0
    assert row["soc"] == row["lb"] == ""
    assert "killed after timeout" in capsys.readouterr().err


def test_analysis_outputs(bench, tmp_path: Path) -> None:
    pytest.importorskip("pandas")
    pytest.importorskip("scipy")
    import analyze

    argv, out = bench
    run_benchmark.main(argv)
    assert analyze.main([str(out), "--out", str(tmp_path / "analysis")]) == 0
    tables = tmp_path / "analysis" / "tables"
    names = ("success", "runtime", "quality", "gap_vs_cbs", "wilcoxon", "search",
             "growth", "summary")  # fmt: skip
    for name in names:
        assert (tables / f"{name}.csv").exists()
        assert (tables / f"{name}.tex").read_text().startswith(r"\begin{table}")
    rates = {
        (row["solver"], row["k"]): float(row["success_rate"])
        for row in read_rows(tables / "success.csv")
    }
    assert rates == {
        (solver, k): rate
        for solver in ("cbs", "ecbs w=1.1")
        for k, rate in (("1", 1.0), ("2", 0.0))
    }
    (gap,) = read_rows(tables / "gap_vs_cbs.csv")
    assert int(gap["pairs"]) == 2 and float(gap["max_gap"]) == 0.0
    figures = tmp_path / "analysis" / "figures"
    for prefix in ("success", "runtime", "ct_generated", "ll_expanded", "peak_mem"):
        assert (figures / f"{prefix}_corridor.pdf").exists()

    # search: per (solver, k) both scens were run; only k=1 is solved.
    for row in read_rows(tables / "search.csv"):
        assert int(row["runs"]) == 2
        assert int(row["solved"]) == (2 if row["k"] == "1" else 0)
        assert float(row["median_peak_mem_mb"]) > 0
        assert (row["median_ll_expanded"] != "") == (row["k"] == "1")
    # summary: 4 instances (2 scens x k=1,2), both solvers solve the same 2.
    summary = read_rows(tables / "summary.csv")
    assert {row["solver"] for row in summary} == {"cbs", "ecbs w=1.1"}
    for row in summary:
        assert (row["instances"], row["solved"], row["common_solved"]) == (
            "4",
            "2",
            "2",
        )
        assert float(row["mean_subopt"]) == 1.0


def test_growth_fit_recovers_known_curves() -> None:
    pytest.importorskip("pandas")
    pytest.importorskip("scipy")
    import analyze
    import pandas as pd

    ks = [10, 20, 30, 40]
    runtime = pd.DataFrame(
        {"map": "m", "solver": ["exp"] * 4 + ["poly"] * 4 + ["short"] * 4,
         "k": ks * 3,
         "median_s": [2 ** (k / 10) for k in ks]       # x2 per 10 agents
                     + [k**3 for k in ks]               # degree 3
                     + [1.0, 2.0, None, None]}          # < 3 points: no fit
    )  # fmt: skip
    rows = {
        row["solver"]: row for row in analyze.growth_table(runtime).to_dict("records")
    }
    assert set(rows) == {"exp", "poly"}
    assert rows["exp"]["factor_per_10_agents"] == pytest.approx(2.0)
    assert rows["exp"]["exp_r2"] == pytest.approx(1.0)
    assert rows["poly"]["loglog_slope"] == pytest.approx(3.0)
    assert rows["poly"]["loglog_r2"] == pytest.approx(1.0)


def test_ablation_wilcoxon_pairs_variants_with_plain_eecbs() -> None:
    pytest.importorskip("pandas")
    pytest.importorskip("scipy")
    import analyze
    import pandas as pd

    rows = []
    for scen in range(6):
        for algo, options, runtime in (("ecbs", "", 3.0), ("eecbs", "", 2.0),
                                       ("eecbs", "wdg", 1.0)):  # fmt: skip
            rows.append({"map": "m", "scen": scen, "k": 10, "seed": 0, "algo": algo,
                         "w": 1.05, "options": options, "solved": True,
                         "runtime_censored": runtime + scen / 100})  # fmt: skip
    frame = pd.DataFrame(rows)
    frame["solver"] = [
        f"{a} w=1.05" + (f" [{o}]" if o else "")
        for a, o in zip(frame["algo"], frame["options"])
    ]
    pairs = {
        (row["a"], row["b"]) for row in analyze.wilcoxon_table(frame).to_dict("records")
    }
    assert pairs == {
        ("ecbs w=1.05", "eecbs w=1.05"),
        ("ecbs w=1.05", "eecbs w=1.05 [wdg]"),
        ("eecbs w=1.05", "eecbs w=1.05 [wdg]"),
    }


def test_profile_solver_reports_components(tmp_path: Path) -> None:
    import profile_solver

    data = tmp_path / "data"
    (data / "maps").mkdir(parents=True)
    (data / "scens").mkdir()
    shutil.copy(data_path("corridor_niche_5x2.map"), data / "maps" / "niche.map")
    shutil.copy(data_path("corridor_niche_5x2.scen"), data / "scens" / "niche.scen")
    case = {"map": "niche", "scen": "niche.scen", "agents": 2}
    config = {
        "timeout_s": 10,
        "cases": [
            {"name": "cbs", **case, "algo": "cbs"},
            {"name": "eecbs-all", **case, "algo": "eecbs", "w": 1.1,
             "options": ["pc", "bypass", "wdg"]},
        ],
    }  # fmt: skip
    config_path = tmp_path / "profile.json"
    config_path.write_text(json.dumps(config))
    out = tmp_path / "profile"
    argv = ["--config", str(config_path), "--out", str(out), "--data-dir", str(data)]
    assert profile_solver.main(argv) == 0

    for name in ("cbs", "eecbs-all"):
        assert (out / f"{name}.prof").stat().st_size > 0
        assert "solved=1" in (out / f"{name}.txt").read_text()
    own = {row["case"]: row for row in read_rows(out / "components_own.csv")}
    inclusive = {
        row["case"]: row for row in read_rows(out / "components_inclusive.csv")
    }
    assert set(own) == {"cbs", "eecbs-all"}
    for case_name, row in own.items():
        shares = [float(v) for k, v in row.items() if k not in ("case", "solved")]
        assert sum(shares) == pytest.approx(1.0, abs=1e-3)
    # The top-level solver file encloses the whole solve.
    assert float(inclusive["cbs"]["cbs.py"]) > 0.9
    assert float(inclusive["eecbs-all"]["eecbs.py"]) > 0.9
