from enum import IntEnum


class CellType(IntEnum):
    EMPTY = 0
    WALL = 1
    FOOD = 2
    WATER = 3
    HAZARD = 4
    BED = 5      # passable; agent heals while standing on it
    # UNKNOWN never appears on the grid itself — only in VisionInput.rays
    # for rays that reach max_distance. Kept here so name→value lookups are uniform.
    UNKNOWN = 6
