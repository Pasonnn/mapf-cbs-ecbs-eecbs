import pytest
from helpers import data_path

from mapf.instance import ScenarioFormatError, load_instance


def load(num_agents: int, map_name: str = "tiny_6x4.map"):
    return load_instance(data_path(map_name), data_path("tiny_6x4.scen"), num_agents)


def test_loads_first_k_agents() -> None:
    instance = load(2)
    grid = instance.grid
    assert instance.num_agents == 2
    assert instance.agents[0].start == grid.cell_at(0, 0)
    assert instance.agents[0].goal == grid.cell_at(5, 3)
    assert instance.agents[1].start == grid.cell_at(5, 0)
    assert instance.agents[1].goal == grid.cell_at(0, 3)
    assert instance.agents[0].scen_optimal_length == 8.0


def test_x_is_column_y_is_row() -> None:
    # Line 3: start (x=2, y=3), goal (x=4, y=1). Reading x/y swapped would put the
    # start on (3, 2), the 'T' obstacle, and loading would fail.
    instance = load(3)
    grid = instance.grid
    start = instance.agents[2].start
    assert start == 3 * 6 + 2
    assert (grid.x_of(start), grid.y_of(start)) == (2, 3)
    assert instance.agents[2].goal == grid.cell_at(4, 1)


def test_too_many_agents_raises() -> None:
    with pytest.raises(ScenarioFormatError):
        load(4)


def test_mismatched_map_raises() -> None:
    with pytest.raises(ScenarioFormatError):
        load(1, map_name="open_3x3.map")
