"""4-connected grid maps in the MovingAI ``.map`` format.

Cells are identified by one integer, ``cell = y * width + x``, where ``x`` is the
column and ``y`` is the row (the MovingAI convention). All solver modules work with
these indices only; :meth:`Grid.position` converts a cell to the ``(row, column)``
pairs used by :mod:`mapf.visualization`.
"""

from collections import deque
from collections.abc import Sequence
from pathlib import Path

UNREACHABLE = -1
PASSABLE_CHARS = frozenset(".GS")  # every other character ('@', 'O', 'T', 'W') blocks


class MapFormatError(ValueError):
    """Raised when a ``.map`` file or a row list is malformed."""


class Grid:
    """Static 4-connected grid with precomputed neighbor lists."""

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
        # Neighbor lists are computed once so search loops never allocate them.
        self._neighbors = [
            self._compute_neighbors(cell) for cell in range(self.num_cells)
        ]

    @classmethod
    def from_file(cls, path: str | Path) -> "Grid":
        """Load a MovingAI map: ``type``, ``height H``, ``width W``, ``map``, H rows."""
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
        """Return ``(row, column)``, the coordinate order used by visualization."""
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
        """Passable cells adjacent to ``cell`` (N/S/E/W). Waiting is not included."""
        return self._neighbors[cell]

    def bfs_distances_from(self, source: int) -> list[int]:
        """Shortest step counts from ``source``; :data:`UNREACHABLE` if disconnected.

        The graph is undirected, so these are also the distances *to* ``source``.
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
