"""Grid map loaded from a MovingAI .map file.

A cell is a single int: cell = y * width + x (x = column, y = row).
"""

from collections import deque
from collections.abc import Sequence
from pathlib import Path

UNREACHABLE = -1
PASSABLE_CHARS = frozenset(".GS")  # '@', 'O', 'T', 'W' are obstacles


class MapFormatError(ValueError):
    """Raised when a ``.map`` file or a row list is malformed."""


class Grid:
    """4-connected grid, neighbors are precomputed."""

    def __init__(self, rows: Sequence[str]) -> None:
        if not rows or not rows[0]:
            raise MapFormatError("grid must not be empty")
        width = len(rows[0])
        if any(len(row) != width for row in rows):
            raise MapFormatError("all grid rows must have the same length")

        self.width = width
        self.height = len(rows)
        self._passable = [char in PASSABLE_CHARS for row in rows for char in row]
        self.num_passable = sum(self._passable)
        # compute neighbors once, A* calls neighbors() a lot
        self._neighbors = [
            self._compute_neighbors(cell) for cell in range(self.num_cells)
        ]

    @classmethod
    def from_file(cls, path: str | Path) -> "Grid":
        """Read a MovingAI map (header: type, height, width, map, then the rows)."""
        lines = Path(path).read_text().splitlines()
        height = width = -1
        index = 0
        while index < len(lines):
            fields = lines[index].split()
            index += 1
            if not fields or fields[0] == "type":
                continue
            if fields[0] == "height":
                height = int(fields[1])
            elif fields[0] == "width":
                width = int(fields[1])
            elif fields[0] == "map":
                break
            else:
                raise MapFormatError(f"unexpected map header {fields[0]!r} in {path}")
        else:
            raise MapFormatError(f"missing 'map' line in {path}")
        if height <= 0 or width <= 0:
            raise MapFormatError(f"missing height/width in {path}")

        rows = [line.rstrip("\r") for line in lines[index : index + height]]
        if len(rows) != height:
            raise MapFormatError(f"expected {height} map rows in {path}")
        if any(len(row) < width for row in rows):
            raise MapFormatError(f"a map row is shorter than width {width} in {path}")
        return cls([row[:width] for row in rows])

    @property
    def num_cells(self) -> int:
        return self.width * self.height

    def cell_at(self, x: int, y: int) -> int:
        return y * self.width + x

    def x_of(self, cell: int) -> int:
        return cell % self.width

    def y_of(self, cell: int) -> int:
        return cell // self.width

    def position(self, cell: int) -> tuple[int, int]:
        """(row, column), used by the visualization."""
        return self.y_of(cell), self.x_of(cell)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def is_valid_cell(self, cell: int) -> bool:
        return 0 <= cell < self.num_cells

    def is_passable(self, cell: int) -> bool:
        return self.is_valid_cell(cell) and self._passable[cell]

    def is_passable_xy(self, x: int, y: int) -> bool:
        return self.in_bounds(x, y) and self._passable[self.cell_at(x, y)]

    def neighbors(self, cell: int) -> tuple[int, ...]:
        """Free cells next to `cell` (N/S/E/W), not including wait."""
        return self._neighbors[cell]

    def bfs_distances_from(self, source: int) -> list[int]:
        """BFS distance from source to every cell (UNREACHABLE if no path).

        Grid is undirected so this is also the distance to source.
        """
        distances = [UNREACHABLE] * self.num_cells
        if not self.is_passable(source):
            return distances
        distances[source] = 0
        frontier = deque([source])
        while frontier:
            cell = frontier.popleft()
            for neighbor in self._neighbors[cell]:
                if distances[neighbor] == UNREACHABLE:
                    distances[neighbor] = distances[cell] + 1
                    frontier.append(neighbor)
        return distances

    def _compute_neighbors(self, cell: int) -> tuple[int, ...]:
        if not self._passable[cell]:
            return ()
        x, y = self.x_of(cell), self.y_of(cell)
        candidates = ((x, y - 1), (x, y + 1), (x + 1, y), (x - 1, y))  # N, S, E, W
        return tuple(
            self.cell_at(nx, ny) for nx, ny in candidates if self.is_passable_xy(nx, ny)
        )
