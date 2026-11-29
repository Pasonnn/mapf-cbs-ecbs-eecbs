import matplotlib
import pytest

matplotlib.use("Agg")

from mapf.visualization import animate_paths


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
