"""View or save the planned paths exported by mapf.cli --paths."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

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
            [], [], marker="o", linestyle="", markersize=11,
            color=colors[index % len(colors)],
        )[0]
        for index in range(len(paths))
    ]  # fmt: skip
    for index, path in enumerate(paths):
        row, column = path[-1]
        axes.plot(
            column, rows - row - 1, marker="s", markerfacecolor="none",
            markeredgewidth=2, markersize=16, color=colors[index % len(colors)],
        )  # fmt: skip
    axes.set_xlabel("Circles: agents  |  Squares: goals  |  Black: walls")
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, help="JSON exported by mapf.cli --paths")
    parser.add_argument("--save", type=Path, metavar="FILE.gif", help="save as GIF")
    args = parser.parse_args(argv)
    if args.save and args.save.suffix != ".gif":
        parser.error("--save requires a .gif filename")

    try:
        data = json.loads(args.paths.read_text())
        paths, obstacles = data["paths"], data["obstacles"]
        if not isinstance(paths, list) or not isinstance(obstacles, list):
            raise ValueError("paths and obstacles must be lists")
        for path in [obstacles, *paths]:
            if not isinstance(path, list) or any(
                not isinstance(cell, list) or len(cell) != 2
                or any(type(coord) is not int or coord < 0 for coord in cell)
                for cell in path
            ):
                raise ValueError("expected [row, column] pairs with non-negative ints")
        figure, animation = animate_paths({tuple(cell) for cell in obstacles}, paths)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(f"cannot read paths: {error}")
    try:
        if args.save:
            animation.save(args.save, writer="pillow")
        else:
            plt.show()
    finally:
        plt.close(figure)


if __name__ == "__main__":
    main()
