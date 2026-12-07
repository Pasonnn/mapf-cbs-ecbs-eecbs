import pytest
from helpers import data_path, load_grid

from mapf.grid import UNREACHABLE, Grid

# tiny_6x4.map:
#   y=0  ......
#   y=1  .@@...
#   y=2  ...T..
#   y=3  G....S


def test_loads_dimensions_and_passability() -> None:
    grid = load_grid("tiny_6x4.map")
    assert (grid.width, grid.height, grid.num_cells) == (6, 4, 24)
    assert grid.num_passable == 21
    assert not grid.is_passable_xy(1, 1)
    assert not grid.is_passable_xy(2, 1)
    assert not grid.is_passable_xy(3, 2)  # 'T' at column 3, row 2
    assert grid.is_passable_xy(2, 3)  # the x/y-swapped cell must be free
    assert grid.is_passable_xy(0, 3)  # 'G'
    assert grid.is_passable_xy(5, 3)  # 'S'
    assert not grid.is_passable_xy(6, 0)
    assert not grid.is_passable_xy(0, -1)


def test_cell_indexing_is_row_major() -> None:
    grid = load_grid("tiny_6x4.map")
    assert grid.cell_at(5, 3) == 23
    assert grid.cell_at(2, 1) == 8
    assert (grid.x_of(23), grid.y_of(23)) == (5, 3)
    assert grid.position(23) == (3, 5)  # (row, column) for visualization


def test_obstacle_characters() -> None:
    grid = Grid([".GS@OTW"])
    assert [grid.is_passable_xy(x, 0) for x in range(7)] == [True] * 3 + [False] * 4


def test_neighbors_are_four_connected_and_skip_obstacles() -> None:
    grid = load_grid("tiny_6x4.map")
    c = grid.cell_at
    assert sorted(grid.neighbors(c(0, 0))) == sorted([c(1, 0), c(0, 1)])
    assert sorted(grid.neighbors(c(1, 0))) == sorted([c(0, 0), c(2, 0)])  # (1,1) wall
    assert sorted(grid.neighbors(c(3, 1))) == sorted([c(3, 0), c(4, 1)])


def test_bfs_distances() -> None:
    grid = load_grid("tiny_6x4.map")
    distances = grid.bfs_distances_from(grid.cell_at(0, 0))
    assert distances[grid.cell_at(0, 0)] == 0
    assert distances[grid.cell_at(5, 3)] == 8
    assert distances[grid.cell_at(1, 2)] == 3
    assert distances[grid.cell_at(1, 1)] == UNREACHABLE


def test_bfs_unreachable_across_wall() -> None:
    grid = load_grid("two_rooms_5x3.map")
    distances = grid.bfs_distances_from(grid.cell_at(0, 0))
    assert distances[grid.cell_at(1, 2)] == 3
    assert distances[grid.cell_at(4, 0)] == UNREACHABLE


def test_missing_file_raises() -> None:
    with pytest.raises(OSError):
        Grid.from_file(data_path("does_not_exist.map"))
