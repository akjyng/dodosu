import pandas as pd

SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Conventions
# ---------------------------------------------------------------------------

TIME_UNIT = "ms"          
TIMELINE = "SCALED"       # e.g. DT will be time / 1.5
TIMEZONE = "UTC"          
MISSING_VALUE = pd.NA     # null


# ---------------------------------------------------------------------------
# Categorical values
# ---------------------------------------------------------------------------

# one judgement per hit object (one row per object in HIT_EVENTS):
#   - circles:  judged by timing of the press
#   - sliders:  judged by the fraction of slider parts hit (head, ticks,
#               repeats, end), as osu stable does for the whole slider
#   - spinners: judged by spin count / score (to be decided?)

HIT_RESULTS = [
    "300", "100", "50", "MISS"
]

OBJECT_TYPES = [
    "HIT_CIRCLE", "SLIDER", "SPINNER"
]


# ---------------------------------------------------------------------------
# Column names
# ---------------------------------------------------------------------------

# shared
REPLAY_ID = "replay_id"
PLAYED_AT = "played_at"
BEATMAP_HASH = "beatmap_hash" # MD5 of the .osu file - 32-char hex + always lowercase
MODS = "mods"

# replays
MODE = "mode"
N300 = "n300"
N100 = "n100"
N50 = "n50"
MISSCOUNT = "misscount"
MAX_COMBO = "max_combo"
SCORE = "score"
SOURCE_FILE = "source_file"
GAME_VERSION= "game_version"

# hit events
OBJECT_INDEX = "object_index"  # position of the object in the map, from 0
OBJECT_TYPE = "object_type"
OBJECT_TIME = "object_time"    # when the object should be hit (scaled timeline)
HIT_ERROR = "hit_error"        # key press time - object time
RESULT = "result"

# Map strains
SECTION_INDEX = "section_index"
SECTION_START = "section_start"
AIM_STRAIN = "aim_strain"
SPEED_STRAIN = "speed_strain"

# Breaks
BREAK_START = "break_start"
BREAK_END = "break_end"


# ---------------------------------------------------------------------------
# Tables
# Each table: {column_name: dtype}, plus which columns form the key
# ---------------------------------------------------------------------------

# one row per play
REPLAYS = {
    "columns": {
        REPLAY_ID: "string",
        PLAYED_AT: "datetime64[ns, UTC]",
        BEATMAP_HASH: "string",
        MODS: "int64",
        MODE: "int64",          # 0 = standard
        N300: "int64",
        N100: "int64",
        N50: "int64",
        MISSCOUNT: "int64",
        MAX_COMBO: "int64",
        SCORE: "int64",
        GAME_VERSION: "int64",
        SOURCE_FILE: "string",
    },
    "key": [REPLAY_ID],
    "nullable": [],
}
HIT_EVENTS = {
    "columns": {
        REPLAY_ID: "string",
        OBJECT_INDEX: "int64",
        OBJECT_TYPE: "category",
        OBJECT_TIME: "float64",  # scaling by DT gives ms as a fracftion
        HIT_ERROR: "Float64",    
        RESULT: "category",
    },
    "key": [REPLAY_ID, OBJECT_INDEX],
    "nullable": [HIT_ERROR],
}

# one row per map + mods + strain
MAP_STRAINS = {
    "columns": {
        BEATMAP_HASH: "string",
        MODS: "int64",
        SECTION_INDEX: "int64",
        SECTION_START: "float64",
        AIM_STRAIN: "float64",
        SPEED_STRAIN: "float64",
    },
    "key": [BEATMAP_HASH, MODS, SECTION_INDEX],
    "nullable": [],
}

# one row per hit object per play with play info and section strain
ALIGNED_HITS = {
    "columns": {
        REPLAY_ID: "string",
        OBJECT_INDEX: "int64",
        PLAYED_AT: "datetime64[ns, UTC]",
        BEATMAP_HASH: "string",
        MODS: "int64",
        OBJECT_TYPE: "category",
        OBJECT_TIME: "float64",
        HIT_ERROR: "Float64",
        RESULT: "category",
        SECTION_INDEX: "int64",
        AIM_STRAIN: "float64",
        SPEED_STRAIN: "float64",
    },
    "key": [REPLAY_ID, OBJECT_INDEX],
    "nullable": [HIT_ERROR],
}

# one row per break in play history
# calculated from BREAK_END - BREAK_START
BREAKS = {
    "columns": {
        BREAK_START: "datetime64[ns, UTC]",
        BREAK_END: "datetime64[ns, UTC]",
    },
    "key": [BREAK_START],
    "nullable": [],
}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate(df, table):
    """
    Check a DataFrame matches a table definition above.

    TODO — things worth checking:
      - are all expected columns present? any unexpected extras?
      - do the dtypes match?
      - is the key actually unique?
      - are categorical columns only using allowed values?
    Raise an error with a clear message on the first problem found.
    """
    raise NotImplementedError