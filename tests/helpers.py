"""Shared helpers for solver tests (small hand-drawn maps live in tests/data)."""

from pathlib import Path

from mapf.grid import Grid
from mapf.instance import AgentTask, Instance

DATA_DIR = Path(__file__).parent / "data"

XY = tuple[int, int]


def data_path(name: str) -> Path:
    return DATA_DIR / name


def load_grid(name: str) -> Grid:
    return Grid.from_file(data_path(name))


def make_instance(map_name: str, start_goal_pairs: list[tuple[XY, XY]]) -> Instance:
    """Instance from a test map and ``((start_x, start_y), (goal_x, goal_y))`` pairs."""
    grid = load_grid(map_name)
    agents = [
        AgentTask(grid.cell_at(*start), grid.cell_at(*goal))
        for start, goal in start_goal_pairs
    ]
    return Instance(grid, agents)
