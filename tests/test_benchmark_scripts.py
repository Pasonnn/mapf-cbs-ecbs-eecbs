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


def test_analysis_outputs(bench, tmp_path: Path) -> None:
    pytest.importorskip("pandas")
    pytest.importorskip("scipy")
    import analyze

    argv, out = bench
    run_benchmark.main(argv)
    assert analyze.main([str(out), "--out", str(tmp_path / "analysis")]) == 0
    tables = tmp_path / "analysis" / "tables"
    for name in ("success", "runtime", "quality", "gap_vs_cbs", "wilcoxon"):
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
    assert (tmp_path / "analysis" / "figures" / "success_corridor.pdf").exists()
