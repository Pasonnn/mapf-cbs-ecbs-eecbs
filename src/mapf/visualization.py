"""View or save the planned paths exported by mapf.cli --paths."""

import argparse
import json
import subprocess
from collections.abc import Sequence
from itertools import chain
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, writers
from matplotlib.axes import Axes
from matplotlib.figure import Figure

Position = tuple[int, int]


def animate_paths(
    obstacles: set[Position],
    paths: Sequence[Sequence[Position]],
    *,
    interval: int = 500,
    shape: tuple[int, int] | None = None,
    title: str = "MAPF replay",
) -> tuple[Figure, FuncAnimation]:
    """Create an animation for already-computed agent paths."""
    if not paths:
        raise ValueError("at least one path is required")
    if any(not path for path in paths):
        raise ValueError("paths must not be empty")
    if interval <= 0:
        raise ValueError("interval must be positive")

    # Older path exports did not include the map dimensions.
    if shape is None:
        shape = (
            max(row for row, _ in chain(obstacles, *paths)) + 1,
            max(column for _, column in chain(obstacles, *paths)) + 1,
        )
    rows, columns = shape
    if any(
        not (0 <= row < rows and 0 <= column < columns)
        for row, column in chain(obstacles, *paths)
    ):
        raise ValueError("coordinate outside the map dimensions")
    # ponytail: dense display for classroom maps; use a sparse view for huge grids.
    if rows * columns > 1_000_000:
        raise ValueError("map exceeds the replay limit of 1,000,000 cells")

    figure, axes = plt.subplots(layout="constrained")
    _draw_grid(axes, rows, columns, obstacles)
    colors = plt.color_sequences["tab20" if len(paths) > 10 else "tab10"]
    marker_size = min(11, 200 / max(rows, columns))
    agents = []
    for index, path in enumerate(paths):
        row, column = path[-1]
        color = colors[index % len(colors)]
        axes.plot(
            column, row, marker="s", markerfacecolor="none", markeredgewidth=1.2,
            markersize=marker_size * 1.35, color=color, linestyle="",
        )  # fmt: skip
        (agent,) = axes.plot(
            [], [], "o", color=color, markersize=marker_size,
            markeredgecolor="0.2", markeredgewidth=0.4,
        )  # fmt: skip
        agents.append(agent)
    axes.set_xlabel("Circles: agents  |  Squares: goals  |  Black: walls")
    frames = max(len(path) for path in paths)

    def update(frame: int) -> list:
        for artist, path in zip(agents, paths):
            row, column = path[min(frame, len(path) - 1)]
            artist.set_data([column], [row])
        axes.set_title(f"{title}\nTick {frame} / {frames - 1}")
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
    walls = [[0] * columns for _ in range(rows)]
    for row, column in obstacles:
        walls[row][column] = 1
    axes.imshow(
        walls, cmap="gray_r", vmin=0, vmax=1, origin="upper", interpolation="nearest"
    )
    axes.set_xticks(range(0, columns, max(1, (columns + 11) // 12)))
    axes.set_yticks(range(0, rows, max(1, (rows + 11) // 12)))
    if max(rows, columns) <= 32:
        axes.set_xticks([x - 0.5 for x in range(columns + 1)], minor=True)
        axes.set_yticks([y - 0.5 for y in range(rows + 1)], minor=True)
        axes.grid(which="minor", color="0.8", linewidth=0.5)
        axes.tick_params(which="minor", length=0)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, help="JSON exported by mapf.cli --paths")
    parser.add_argument("--save", type=Path, help="save a GIF or MP4 (requires FFmpeg)")
    parser.add_argument(
        "--interval", type=int, default=500, help="milliseconds per tick"
    )
    parser.add_argument("--title", default="MAPF replay", help="title above the map")
    args = parser.parse_args(argv)
    writer = None
    if args.save:
        writer = {".gif": "pillow", ".mp4": "ffmpeg"}.get(args.save.suffix)
        if writer is None:
            parser.error("--save requires a .gif or .mp4 filename")
        if writer == "ffmpeg" and not writers.is_available(writer):
            parser.error("MP4 export requires FFmpeg on PATH; use .gif without it")
    if args.interval <= 0:
        parser.error("--interval must be positive")

    try:
        data = json.loads(args.paths.read_text())
        paths, obstacles = data["paths"], data["obstacles"]
        if not isinstance(paths, list) or not isinstance(obstacles, list):
            raise ValueError("paths and obstacles must be lists")
        for path in [obstacles, *paths]:
            if not isinstance(path, list) or any(
                not isinstance(cell, list)
                or len(cell) != 2
                or any(type(coord) is not int or coord < 0 for coord in cell)
                for cell in path
            ):
                raise ValueError("expected [row, column] pairs with non-negative ints")
        shape = data.get("shape")
        if shape is not None and (
            not isinstance(shape, list)
            or len(shape) != 2
            or any(type(size) is not int or size <= 0 for size in shape)
        ):
            raise ValueError("shape must be [height, width] with positive ints")
        figure, animation = animate_paths(
            {tuple(cell) for cell in obstacles}, paths,
            shape=tuple(shape) if shape is not None else None,
            interval=args.interval, title=args.title,
        )  # fmt: skip
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(f"cannot read paths: {error}")
    try:
        if args.save:
            if writer == "ffmpeg":
                animation.save(
                    args.save,
                    writer=writer,
                    dpi=160,
                    codec="h264",
                    extra_args=["-pix_fmt", "yuv420p", "-movflags", "+faststart"],
                )
            else:
                animation.save(args.save, writer=writer)
        else:
            plt.show()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(f"cannot save replay: {error}")
    finally:
        plt.close(figure)


if __name__ == "__main__":
    main()
