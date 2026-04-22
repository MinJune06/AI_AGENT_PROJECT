from enum import IntEnum


class CellType(IntEnum):
    EMPTY = 0
    WALL = 1
    FOOD = 2
    WATER = 3
    HAZARD = 4
    # UNKNOWN never appears on the grid itself — only in Perception.vision
    # for cells occluded by walls. Kept here so cell-name lookups are uniform.
    UNKNOWN = 5
