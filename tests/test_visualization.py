import json

import matplotlib
import pytest
from helpers import data_path
from PIL import Image

matplotlib.use("Agg")

from matplotlib import pyplot as plt

from mapf.cli import main as solve
from mapf.visualization import animate_paths, main


def test_animation_keeps_full_map_and_parks_early_arrivals(tmp_path) -> None:
    figure, animation = animate_paths(
        {(1, 1)},
        [[(0, 0), (0, 1)], [(2, 2)]],
        shape=(4, 6),
    )
    try:
        (axes,) = figure.axes
        grid = axes.images[0].get_array()
        assert grid.shape == (4, 6)
        assert grid[1, 1] == 1 and grid.sum() == 1
        assert axes.get_ylim() == (3.5, -0.5)  # row 0 is at the top
        agents = [line for line in axes.lines if line.get_marker() == "o"]
        positions = []

        def record_frame(_tick, _total):
            positions.append([line.get_data() for line in agents])

        animation.save(
            tmp_path / "render.gif", writer="pillow", progress_callback=record_frame
        )
        assert positions == [[([0], [0]), ([2], [2])], [([1], [0]), ([2], [2])]]
    finally:
        plt.close(figure)


def test_animation_requires_at_least_one_path() -> None:
    with pytest.raises(ValueError, match="at least one path"):
        animate_paths(set(), [])


def test_animation_rejects_empty_agent_paths() -> None:
    with pytest.raises(ValueError, match="paths must not be empty"):
        animate_paths(set(), [[]])


def test_solver_path_export_to_animated_gif(tmp_path) -> None:
    paths = tmp_path / "paths.json"
    movie = tmp_path / "paths.gif"
    assert solve([
        "--map", str(data_path("corridor_niche_5x2.map")),
        "--scen", str(data_path("corridor_niche_5x2.scen")),
        "--algo", "cbs", "--agents", "2", "--paths", str(paths),
        "--out", str(tmp_path / "result.csv"),
    ]) == 0  # fmt: skip
    main([str(paths), "--save", str(movie), "--interval", "250"])
    with Image.open(movie) as image:
        assert image.format == "GIF"
        assert image.n_frames == 8  # timestep 0 through the optimal makespan of 7
        assert image.info["duration"] == 250


@pytest.mark.parametrize(
    ("fields", "message"),
    [({"paths": [[[0, "bad"]]]}, "expected [row, column] pairs"),
     ({"shape": [True, 2]}, "shape must be [height, width]"),
     ({"shape": [1, 1], "paths": [[[0, 1]]]}, "outside the map dimensions"),
     ({"shape": [1_000_001, 1]}, "exceeds the replay limit")],
)  # fmt: skip
def test_visualization_rejects_invalid_export(
    tmp_path, capsys, fields, message
) -> None:
    paths = tmp_path / "invalid.json"
    paths.write_text(json.dumps({"obstacles": [], "paths": [[[0, 0]]]} | fields))
    movie = tmp_path / "paths.gif"
    with pytest.raises(SystemExit) as error:
        main([str(paths), "--save", str(movie)])
    assert error.value.code == 2
    assert message in capsys.readouterr().err
    assert not movie.exists()


def test_replay_accepts_exports_without_shape(tmp_path) -> None:
    paths = tmp_path / "old.json"
    paths.write_text(json.dumps({"obstacles": [[1, 1]], "paths": [[[0, 0], [0, 1]]]}))
    movie = tmp_path / "paths.gif"
    main([str(paths), "--save", str(movie)])
    with Image.open(movie) as image:
        assert image.n_frames == 2


def test_mp4_requires_ffmpeg(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(SystemExit) as error:
        main(["paths.json", "--save", str(tmp_path / "paths.mp4")])
    assert error.value.code == 2
    assert "MP4 export requires FFmpeg on PATH" in capsys.readouterr().err
