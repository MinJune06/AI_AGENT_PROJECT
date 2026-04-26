"""Central configuration. All tunable numbers and colors live here."""

# --- Grid ---
GRID_WIDTH = 40
GRID_HEIGHT = 30
CELL_SIZE = 20

# --- Window layout ---
WINDOW_WIDTH = 1200
WINDOW_HEIGHT = 700
WORLD_AREA_WIDTH = 800
HUD_AREA_WIDTH = WINDOW_WIDTH - WORLD_AREA_WIDTH

# --- Spawning (Checkpoint 1) ---
RANDOM_SEED = 42
NUM_INNER_WALLS = 40
NUM_FOOD = 20
NUM_WATER = 15
NUM_HAZARDS = 10
NUM_BED = 2
BED_HEAL_RATE = 0.5          # health per tick while standing on BED

# --- Rendering ---
FPS = 60
DRAW_GRID_LINES = True

# --- Simulation (Checkpoint 2) ---
TPS_DEFAULT = 10            # ticks per second (MD: "1초당 10틱")
TPS_MIN = 1
TPS_MAX = 60
TPS_STEP = 2

# --- Resource regeneration (Checkpoint 6 preparation) ---
FOOD_RESPAWN_INTERVAL = 80       # 0 disables regeneration
WATER_RESPAWN_INTERVAL = 60      # faster than food: thirst drains faster than hunger

# --- Agent internal state (Checkpoint 2) ---
AGENT_START_HUNGER = 0.0
AGENT_START_THIRST = 0.0
AGENT_START_HEALTH = 100.0

HUNGER_PER_TICK = 0.1
THIRST_PER_TICK = 0.15
HEALTH_DRAIN_PER_TICK = 0.2
HEALTH_DRAIN_THRESHOLD = 80.0
HAZARD_DAMAGE_PER_TICK = 1.0   # standing on HAZARD at end of tick

EAT_RESTORE = 30.0
DRINK_RESTORE = 30.0
REST_HEALTH_GAIN = 0.5
REST_STATE_CAP = 70.0           # REST only works if hunger AND thirst <= this

# --- Agent colors ---
COLOR_AGENT_HEALTHY = (80, 200, 100)
COLOR_AGENT_WOUNDED = (220, 60, 60)

# --- HUD colors ---
COLOR_HUD_BAR_BG = (60, 60, 70)
COLOR_HUD_BAR_HUNGER = (220, 160, 60)
COLOR_HUD_BAR_THIRST = (60, 160, 220)
COLOR_HUD_BAR_HEALTH = (80, 200, 100)
COLOR_HUD_HEADER = (240, 240, 240)

# --- Brain (Checkpoint 4) ---
BRAIN_SEED = 42
GLANCE_BACK_INTERVAL = 20        # ticks between periodic rear checks (MD suggested ~20)
WANDER_FORWARD_PROB = 0.6        # chance to step forward when wandering
DECISION_HISTORY_SIZE = 6        # how many recent decisions the HUD shows
STUCK_HISTORY_LENGTH = 20
STUCK_UNIQUE_POSITION_THRESHOLD = 2
TARGET_COMMITMENT_TTL = 15       # ticks to stay committed to a seek target

# =============================================
# EXPERIMENT MODE
# Controlled-experiment conditions: fixed seed, fixed respawn, world reset per life.
# =============================================
EXPERIMENT_MODE = True
EXPERIMENT_RANDOM_SEED = 42
EXPERIMENT_FIXED_RESPAWN_POS = (34, 9)
EXPERIMENT_FIXED_RESPAWN_FACING = "NORTH"
EXPERIMENT_MAX_LIVES = 4
EXPERIMENT_RESET_WORLD_ON_RESPAWN = True
EXPERIMENT_DUMP_STATE_SNAPSHOTS = True   # meaningful only when EXPERIMENT_MODE

# --- Vision / binocular (Phase 2a Checkpoint 2) ---
VISION_FOV_DEGREES     = 120             # total horizontal FOV per eye
VISION_RAYS_PER_EYE    = 24              # rays sampled across FOV
VISION_MAX_DISTANCE    = 10.0            # grid cells; caps at 'UNKNOWN'
VISION_RAY_STEP        = 0.1             # passed to Grid.raycast (matches default)
LEFT_EYE_OFFSET_LOCAL  = (-0.3, 0.4)     # (lateral, forward) in agent-local cells
RIGHT_EYE_OFFSET_LOCAL = (+0.3, 0.4)     # declared now; Checkpoint 3 uses it
COLOR_VISION_RAY_LEFT  = (80, 200, 240)  # cyan-ish overlay for left-eye rays
COLOR_VISION_RAY_RIGHT = (240, 140, 180) # pink/salmon overlay for right-eye rays
VISION_STRIP_HEIGHT_PX = 48              # HUD 1D strip band height

# --- Colors (R, G, B) ---
COLOR_BACKGROUND = (25, 25, 30)
COLOR_GRID_LINE = (55, 55, 60)
COLOR_EMPTY = (210, 210, 210)
COLOR_WALL = (70, 70, 70)
COLOR_FOOD = (220, 60, 60)
COLOR_WATER = (60, 120, 220)
COLOR_HAZARD_FILL = (10, 10, 10)
COLOR_HAZARD_BORDER = (220, 60, 60)
COLOR_HUD_TEXT = (200, 200, 200)
COLOR_UNKNOWN = (40, 40, 48)             # HUD vision strip: cap distance / out-of-bounds
COLOR_BED = (180, 140, 220)              # soft purple
