import json

import matplotlib
import pytest
from helpers import data_path
from PIL import Image

matplotlib.use("Agg")

from mapf.cli import main as solve
from mapf.visualization import animate_paths, main


def test_animation_handles_paths_with_different_lengths() -> None:
    figure, animation = animate_paths(
        {(1, 1)},
        [[(0, 0), (0, 1)], [(2, 2)]],
    )

    assert len(list(animation.new_frame_seq())) == 2
    assert len(figure.axes[0].patches) == 1
    animation._draw_was_started = True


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
    main([str(paths), "--save", str(movie)])
    with Image.open(movie) as image:
        assert image.format == "GIF"
        assert image.n_frames == 8  # timestep 0 through the optimal makespan of 7


def test_visualization_rejects_malformed_coordinates(tmp_path, capsys) -> None:
    paths = tmp_path / "invalid.json"
    paths.write_text(json.dumps({"obstacles": [], "paths": [[[0, "bad"]]]}))
    with pytest.raises(SystemExit) as error:
        main([str(paths), "--save", str(tmp_path / "paths.gif")])
    assert error.value.code == 2
    assert "expected [row, column] pairs" in capsys.readouterr().err
    assert not (tmp_path / "paths.gif").exists()
