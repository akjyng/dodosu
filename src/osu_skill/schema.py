import polars as pl

SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Conventions
# ---------------------------------------------------------------------------

TIME_UNIT = "ms"          
TIMELINE = "SCALED"       # e.g. DT will be time / 1.5
TIMEZONE = "UTC"          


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

HIT_RESULT_DTYPE = pl.Enum(HIT_RESULTS)
OBJECT_TYPE_DTYPE = pl.Enum(OBJECT_TYPES)
TIMESTAMP_DTYPE = pl.Datetime(time_unit="us", time_zone=TIMEZONE)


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
        REPLAY_ID: pl.String,
        PLAYED_AT: TIMESTAMP_DTYPE,
        BEATMAP_HASH: pl.String,
        MODS: pl.Int64,
        MODE: pl.Int64,          # 0 = standard
        N300: pl.Int64,
        N100: pl.Int64,
        N50: pl.Int64,
        MISSCOUNT: pl.Int64,
        MAX_COMBO: pl.Int64,
        SCORE: pl.Int64,
        GAME_VERSION: pl.Int64,
        SOURCE_FILE: pl.String,
    },
    "key": [REPLAY_ID],
    "nullable": [],
}
HIT_EVENTS = {
    "columns": {
        REPLAY_ID: pl.String,
        OBJECT_INDEX: pl.Int64,
        OBJECT_TYPE: OBJECT_TYPE_DTYPE,
        OBJECT_TIME: pl.Float64,  # scaling by DT gives ms as a fraction
        HIT_ERROR: pl.Float64,    
        RESULT: HIT_RESULT_DTYPE,
    },
    "key": [REPLAY_ID, OBJECT_INDEX],
    "nullable": [HIT_ERROR],
}

# one row per map + mods + strain
MAP_STRAINS = {
    "columns": {
        BEATMAP_HASH: pl.String,
        MODS: pl.Int64,
        SECTION_INDEX: pl.Int64,
        SECTION_START: pl.Float64,
        AIM_STRAIN: pl.Float64,
        SPEED_STRAIN: pl.Float64,
    },
    "key": [BEATMAP_HASH, MODS, SECTION_INDEX],
    "nullable": [],
}

# one row per hit object per play with play info and section strain
ALIGNED_HITS = {
    "columns": {
        REPLAY_ID: pl.String,
        OBJECT_INDEX: pl.Int64,
        PLAYED_AT: TIMESTAMP_DTYPE,
        BEATMAP_HASH: pl.String,
        MODS: pl.Int64,
        OBJECT_TYPE: OBJECT_TYPE_DTYPE,
        OBJECT_TIME: pl.Float64,
        HIT_ERROR: pl.Float64,
        RESULT: HIT_RESULT_DTYPE,
        SECTION_INDEX: pl.Int64,
        AIM_STRAIN: pl.Float64,
        SPEED_STRAIN: pl.Float64,
    },
    "key": [REPLAY_ID, OBJECT_INDEX],
    "nullable": [HIT_ERROR],
}

# one row per break in play history
# calculated from BREAK_END - BREAK_START
BREAKS = {
    "columns": {
        BREAK_START: TIMESTAMP_DTYPE,
        BREAK_END: TIMESTAMP_DTYPE,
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