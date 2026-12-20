import csv
import json

import pytest
from helpers import data_path

from mapf.cli import CSV_COLUMNS, main


def run(tmp_path, *extra: str, scen: str = "tiny_6x4.scen", map_name="tiny_6x4.map"):
    out = tmp_path / "result.csv"
    argv = [
        "--map", str(data_path(map_name)), "--scen", str(data_path(scen)),
        "--out", str(out), *extra,
    ]  # fmt: skip
    return main(argv), out


def read_rows(out):
    with out.open() as file:
        return list(csv.DictReader(file))


def test_appends_exactly_one_row_per_run_with_header(tmp_path) -> None:
    code, out = run(tmp_path, "--agents", "2", "--algo", "cbs")
    assert code == 0
    run(tmp_path, "--agents", "3", "--algo", "cbs", "--seed", "7")
    lines = out.read_text().splitlines()
    assert lines[0] == ",".join(CSV_COLUMNS)
    assert len(lines) == 3

    rows = read_rows(out)
    assert rows[0]["map"] == "tiny_6x4.map"
    assert rows[0]["k"] == "2"
    assert rows[0]["algo"] == "cbs"
    assert rows[0]["w"] == "1.0"
    assert rows[0]["solved"] == "1"
    assert rows[0]["soc"] == rows[0]["lb"] == "16"
    assert rows[0]["subopt"] == "1.000000"
    assert rows[1]["seed"] == "7"
    assert rows[1]["soc"] == "20"


def test_unsolved_row_has_empty_cost_fields(tmp_path) -> None:
    scen = tmp_path / "swap.scen"
    scen.write_text(
        "version 1\n"
        "0\tcorridor_5x1.map\t5\t1\t0\t0\t4\t0\t4\n"
        "0\tcorridor_5x1.map\t5\t1\t4\t0\t0\t0\t4\n"
    )
    paths = tmp_path / "paths.json"
    code, out = run(
        tmp_path, "--agents", "2", "--algo", "cbs", "--timeout", "0.3",
        "--paths", str(paths), scen=str(scen), map_name="corridor_5x1.map",
    )  # fmt: skip
    assert code == 0
    (row,) = read_rows(out)
    assert row["solved"] == "0"
    assert row["soc"] == row["lb"] == row["subopt"] == row["makespan"] == ""
    assert not paths.exists()


def test_writes_paths_for_visualization(tmp_path) -> None:
    paths_file = tmp_path / "paths.json"
    run(tmp_path, "--agents", "1", "--algo", "cbs", "--paths", str(paths_file))
    data = json.loads(paths_file.read_text())
    assert data["shape"] == [4, 6]
    assert data["paths"][0][0] == [0, 0]  # (row, column) of the start
    assert data["paths"][0][-1] == [3, 5]
    assert [1, 1] in data["obstacles"]


def test_eecbs_options_are_recorded(tmp_path) -> None:
    code, out = run(
        tmp_path, "--agents", "3", "--algo", "eecbs", "--w", "1.1",
        "--prioritize-conflicts", "--bypass", "--wdg",
    )  # fmt: skip
    assert code == 0
    (row,) = read_rows(out)
    assert row["algo"] == "eecbs"
    assert row["options"] == "pc+bypass+wdg"
    assert row["solved"] == "1"
    assert int(row["lb"]) <= 20 <= int(row["soc"]) <= 1.1 * int(row["lb"])


def test_eecbs_options_need_eecbs(tmp_path) -> None:
    code, out = run(tmp_path, "--agents", "1", "--algo", "ecbs", "--wdg")
    assert code == 2
    assert not out.exists()


def test_bad_instance_writes_nothing(tmp_path) -> None:
    code, out = run(tmp_path, "--agents", "99", "--algo", "cbs")
    assert code == 2
    assert not out.exists()


def test_ecbs_row_records_w_and_bound(tmp_path) -> None:
    code, out = run(tmp_path, "--agents", "3", "--algo", "ecbs", "--w", "1.2")
    assert code == 0
    (row,) = read_rows(out)
    assert row["algo"] == "ecbs"
    assert row["w"] == "1.2"
    assert row["solved"] == "1"
    soc, lb = int(row["soc"]), int(row["lb"])
    assert lb <= 20 <= soc <= 1.2 * lb  # optimal SOC of this instance is 20
    assert float(row["subopt"]) == pytest.approx(soc / lb, abs=1e-6)


@pytest.mark.parametrize(
    ("flag", "value"),
    [("--w", "0.5"), ("--w", "nan"), ("--w", "inf"),
     ("--timeout", "0"), ("--timeout", "-1"), ("--timeout", "inf"),
     ("--timeout", "nan")],
)  # fmt: skip
def test_invalid_bound_or_timeout_writes_nothing(tmp_path, flag, value) -> None:
    code, out = run(tmp_path, "--agents", "1", "--algo", "ecbs", flag, value)
    assert code == 2
    assert not out.exists()
