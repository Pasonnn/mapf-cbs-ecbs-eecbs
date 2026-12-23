"""MAPF instance = grid + agents read from a MovingAI .scen file."""

from dataclasses import dataclass, field
from pathlib import Path as FilePath

from mapf.grid import Grid

# path[t] = cell of the agent at time t. After the last step the agent just stays
# at its goal.
Path = tuple[int, ...]


class ScenarioFormatError(ValueError):
    """Bad .scen file, or it does not match the map."""


@dataclass(frozen=True)
class AgentTask:
    start: int
    goal: int
    scen_optimal_length: float = 0.0  # from the .scen file, not used by solvers


@dataclass
class Instance:
    grid: Grid
    agents: list[AgentTask] = field(default_factory=list)

    @property
    def num_agents(self) -> int:
        return len(self.agents)


def load_instance(
    map_path: str | FilePath, scen_path: str | FilePath, num_agents: int
) -> Instance:
    """Load the map and the first `num_agents` agents of the scenario.

    .scen: "version 1", then one agent per line, 9 tab-separated fields
    (bucket, map, width, height, start_x, start_y, goal_x, goal_y, optimal_length).
    """
    if num_agents <= 0:
        raise ValueError("num_agents must be positive")
    grid = Grid.from_file(map_path)
    lines = FilePath(scen_path).read_text().splitlines()
    if not lines or not lines[0].startswith("version"):
        raise ScenarioFormatError(f"{scen_path} must start with a 'version' line")

    agents: list[AgentTask] = []
    for line_number, line in enumerate(lines[1:], start=2):
        if len(agents) == num_agents:
            break
        if not line.strip():
            continue
        fields = line.rstrip("\r").split("\t")
        if len(fields) != 9:
            # our hand-made test files use spaces instead of tabs
            fields = line.split()
        if len(fields) != 9:
            raise ScenarioFormatError(f"line {line_number} of {scen_path}: 9 fields")

        map_width, map_height = int(fields[2]), int(fields[3])
        start_x, start_y, goal_x, goal_y = (int(value) for value in fields[4:8])
        if (map_width, map_height) != (grid.width, grid.height):
            raise ScenarioFormatError(
                f"line {line_number} of {scen_path}: map size does not match map file"
            )
        if not grid.is_passable_xy(start_x, start_y) or not grid.is_passable_xy(
            goal_x, goal_y
        ):
            raise ScenarioFormatError(
                f"line {line_number} of {scen_path}: start or goal is blocked"
            )
        agents.append(
            AgentTask(
                start=grid.cell_at(start_x, start_y),
                goal=grid.cell_at(goal_x, goal_y),
                scen_optimal_length=float(fields[8]),
            )
        )

    if len(agents) < num_agents:
        raise ScenarioFormatError(
            f"{scen_path} has {len(agents)} agents, {num_agents} requested"
        )
    return Instance(grid, agents)
