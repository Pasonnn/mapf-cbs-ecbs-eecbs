"""Small Matplotlib demo for visualizing planned MAPF paths.

The visualization is intentionally independent of any solver implementation.
"""

from collections.abc import Sequence

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.axes import Axes
from matplotlib.figure import Figure

Position = tuple[int, int]


def animate_paths(
    obstacles: set[Position],
    paths: Sequence[Sequence[Position]],
    *,
    interval: int = 500,
) -> tuple[Figure, FuncAnimation]:
    """Create an animation for already-computed agent paths."""
    if not paths:
        raise ValueError("at least one path is required")
    if any(not path for path in paths):
        raise ValueError("paths must not be empty")

    rows = max(row for path in paths for row, _ in path) + 1
    columns = max(column for path in paths for _, column in path) + 1
    rows = max(rows, max((row for row, _ in obstacles), default=-1) + 1)
    columns = max(columns, max((column for _, column in obstacles), default=-1) + 1)

    figure, axes = plt.subplots()
    _draw_grid(axes, rows, columns, obstacles)
    colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    agents = [
        axes.plot(
            [], [], marker="o", linestyle="", color=colors[index % len(colors)]
        )[0]
        for index in range(len(paths))
    ]

    frames = max(len(path) for path in paths)

    def update(frame: int) -> list:
        for artist, path in zip(agents, paths):
            row, column = path[min(frame, len(path) - 1)]
            artist.set_data([column], [rows - row - 1])
        axes.set_title(f"MAPF demo — timestep {frame}")
        return agents

    animation = FuncAnimation(
        figure,
        update,
        frames=frames,
        interval=interval,
        blit=False,
        repeat=False,
    )
    return figure, animation


def _draw_grid(axes: Axes, rows: int, columns: int, obstacles: set[Position]) -> None:
    axes.set_xlim(-0.5, columns - 0.5)
    axes.set_ylim(-0.5, rows - 0.5)
    axes.set_xticks(range(columns))
    axes.set_yticks(range(rows))
    axes.set_xticklabels(range(columns))
    axes.set_yticklabels(reversed(range(rows)))
    axes.grid(True)
    for row, column in obstacles:
        axes.add_patch(
            plt.Rectangle((column - 0.5, rows - row - 1.5), 1, 1, color="black")
        )
    axes.set_aspect("equal")


def main() -> None:
    obstacles = {(1, 1), (1, 2), (2, 2)}
    paths = [
        [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (3, 2)],
        [(3, 4), (2, 4), (1, 4), (0, 4), (0, 3), (0, 2)],
    ]
    figure, _ = animate_paths(obstacles, paths)
    plt.show()


if __name__ == "__main__":
    main()
